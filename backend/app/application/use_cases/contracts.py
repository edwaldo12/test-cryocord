from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from app.application.ports.clock import Clock
from app.application.ports.id_generator import IdGenerator
from app.application.services import complete_signing
from app.application.types import UowFactory
from app.domain.entities import Contract, Customer
from app.domain.enums import InvoiceStatus, LeadStage
from app.domain.errors import ConflictError, NotFoundError, ValidationError
from app.domain.outbox import CREATE_INVOICE, OutboxEvent


@dataclass(frozen=True)
class CreateContractInput:
    lead_id: int
    customer_name: str
    contract_title: str
    amount: Decimal
    currency: str
    customer_email: str | None = None


class CreateContract:
    def __init__(
        self, uow_factory: UowFactory, clock: Clock, id_generator: IdGenerator
    ) -> None:
        self._uow_factory = uow_factory
        self._clock = clock
        self._ids = id_generator

    def execute(self, data: CreateContractInput) -> Contract:
        now = self._clock.now()
        with self._uow_factory() as uow:
            lead = uow.leads.get(data.lead_id)
            if lead is None:
                raise NotFoundError(f"Lead {data.lead_id} not found")

            customer = uow.customers.get_by_name(data.customer_name)
            if customer is None:
                customer = uow.customers.add(
                    Customer.create(
                        name=data.customer_name, email=data.customer_email, now=now
                    )
                )

            contract = Contract.create(
                lead_id=lead.id,
                customer_id=customer.id,
                title=data.contract_title,
                amount=data.amount,
                currency=data.currency,
                idempotency_key=self._ids.new_id(),
                now=now,
            )
            contract = uow.contracts.add(contract)

            if lead.advance_to(LeadStage.CONTRACT_CREATED, now):
                uow.leads.update(lead)

            uow.commit()
            return contract


class SignContract:
    """Manual signing endpoint (POST /contracts/{id}/sign). Idempotent."""

    def __init__(self, uow_factory: UowFactory, clock: Clock, max_attempts: int) -> None:
        self._uow_factory = uow_factory
        self._clock = clock
        self._max_attempts = max_attempts

    def execute(self, contract_id: int) -> Contract:
        with self._uow_factory() as uow:
            contract = uow.contracts.get(contract_id)
            if contract is None:
                raise NotFoundError(f"Contract {contract_id} not found")
            complete_signing(
                uow, contract, now=self._clock.now(), max_attempts=self._max_attempts
            )
            uow.commit()
            return contract


class RetryInvoice:
    """Re-arm a FAILED invoice job for another attempt (manual recovery)."""

    def __init__(self, uow_factory: UowFactory, clock: Clock, max_attempts: int) -> None:
        self._uow_factory = uow_factory
        self._clock = clock
        self._max_attempts = max_attempts

    def execute(self, contract_id: int) -> Contract:
        now = self._clock.now()
        with self._uow_factory() as uow:
            contract = uow.contracts.get(contract_id)
            if contract is None:
                raise NotFoundError(f"Contract {contract_id} not found")
            if contract.invoice_status == InvoiceStatus.CREATED:
                raise ConflictError("Invoice already created for this contract")
            if not contract.can_create_invoice():
                raise ValidationError(
                    "Contract is not in a state where an invoice can be created"
                )

            contract.begin_invoice(now)
            uow.contracts.update(contract)

            jobs = [e for e in uow.outbox.find_by_contract(contract_id) if e.type == CREATE_INVOICE]
            if jobs:
                for job in jobs:
                    job.reset_for_retry(now)
                    uow.outbox.update(job)
            else:
                uow.outbox.add(
                    OutboxEvent.create_invoice_job(
                        contract_id=contract_id, now=now, max_attempts=self._max_attempts
                    )
                )
            uow.commit()
            return contract


class GetContract:
    def __init__(self, uow_factory: UowFactory) -> None:
        self._uow_factory = uow_factory

    def execute(self, contract_id: int) -> Contract:
        with self._uow_factory() as uow:
            contract = uow.contracts.get(contract_id)
            if contract is None:
                raise NotFoundError(f"Contract {contract_id} not found")
            return contract


class ListContracts:
    def __init__(self, uow_factory: UowFactory) -> None:
        self._uow_factory = uow_factory

    def execute(self) -> list[Contract]:
        with self._uow_factory() as uow:
            return uow.contracts.list()

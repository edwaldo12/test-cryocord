from __future__ import annotations

from decimal import Decimal

from app.application.ports.clock import Clock
from app.application.ports.providers import PaymentGateway, PaymentIntent
from app.application.types import UowFactory
from app.domain.entities import Contract
from app.domain.enums import ContractStatus, LeadStage, PaymentStatus
from app.domain.errors import NotFoundError, ValidationError

PAYMENT_PROVIDER = "payment"


class HandlePaymentWebhook:
    """Idempotent payment callback. Updates payment state only — it never triggers
    invoice creation, satisfying 'payment updates do not create another invoice'."""

    def __init__(self, uow_factory: UowFactory, clock: Clock) -> None:
        self._uow_factory = uow_factory
        self._clock = clock

    def execute(
        self,
        *,
        contract_id: int,
        payment_status: PaymentStatus,
        provider_event_id: str,
        amount: Decimal | None = None,
        currency: str | None = None,
    ) -> Contract:
        now = self._clock.now()
        with self._uow_factory() as uow:
            contract = uow.contracts.get(contract_id)
            if contract is None:
                raise NotFoundError(f"Contract {contract_id} not found")

            if uow.processed_events.exists(PAYMENT_PROVIDER, provider_event_id):
                return contract

            _validate_payment(contract, amount, currency)
            uow.processed_events.add(PAYMENT_PROVIDER, provider_event_id, now)

            if payment_status == PaymentStatus.PAID:
                contract.mark_paid(now, amount=amount, provider_event_id=provider_event_id)
                uow.contracts.update(contract)
                if contract.status == ContractStatus.PAID:
                    lead = uow.leads.get(contract.lead_id)
                    if lead is not None and lead.advance_to(LeadStage.PAID, now):
                        uow.leads.update(lead)

            uow.commit()
            return contract


class CreatePayment:
    """Mock payment *gateway sandbox*: simulates creating a Stripe-style payment
    intent/link. With ``auto_callback`` on (in-process mock), it fires the paid
    webhook back; with the HTTP provider, the standalone server delivers it."""

    def __init__(
        self,
        uow_factory: UowFactory,
        clock: Clock,
        payment_gateway: PaymentGateway,
        webhook: HandlePaymentWebhook,
        auto_callback: bool,
    ) -> None:
        self._uow_factory = uow_factory
        self._clock = clock
        self._gateway = payment_gateway
        self._webhook = webhook
        self._auto_callback = auto_callback

    def execute(self, contract_id: int) -> tuple[Contract, PaymentIntent]:
        now = self._clock.now()
        with self._uow_factory() as uow:
            contract = uow.contracts.get(contract_id)
            if contract is None:
                raise NotFoundError(f"Contract {contract_id} not found")
            customer = uow.customers.get(contract.customer_id)
            customer_name = customer.name if customer else "Customer"
            amount = contract.amount
            currency = contract.currency

        intent = self._gateway.create_payment(
            contract_id=contract_id,
            amount=amount,
            currency=currency,
            customer_name=customer_name,
        )

        with self._uow_factory() as uow:
            contract = uow.contracts.get(contract_id)
            contract.extra = {**contract.extra, "payment_intent_id": intent.intent_id}
            contract.updated_at = now
            uow.contracts.update(contract)
            uow.commit()

        if self._auto_callback:
            contract = self._webhook.execute(
                contract_id=contract_id,
                payment_status=PaymentStatus.PAID,
                provider_event_id=intent.event_id,
                amount=amount,
                currency=currency,
            )
        else:
            contract = self._reload(contract_id)
        return contract, intent

    def _reload(self, contract_id: int) -> Contract:
        with self._uow_factory() as uow:
            contract = uow.contracts.get(contract_id)
            if contract is None:
                raise NotFoundError(f"Contract {contract_id} not found")
            return contract


def _validate_payment(contract: Contract, amount: Decimal | None, currency: str | None) -> None:
    if currency is not None and currency.upper() != contract.currency:
        raise ValidationError(
            f"Payment currency {currency} does not match contract currency {contract.currency}"
        )
    if amount is not None and amount != contract.amount:
        raise ValidationError(
            f"Payment amount {amount} does not match contract amount {contract.amount}"
        )

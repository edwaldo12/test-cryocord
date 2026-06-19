from __future__ import annotations

from datetime import datetime

from sqlalchemy import and_, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain.entities import Contract, Customer, Lead
from app.domain.enums import ContractStatus, OutboxStatus
from app.domain.errors import NotFoundError
from app.domain.outbox import OutboxEvent
from app.infrastructure.db import mappers
from app.infrastructure.db.models import (
    ContractModel,
    CustomerModel,
    LeadModel,
    OutboxEventModel,
    ProcessedEventModel,
)


class SqlLeadRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def add(self, lead: Lead) -> Lead:
        m = LeadModel()
        mappers.lead_apply(m, lead)
        self._s.add(m)
        self._s.flush()
        lead.id = m.id
        return lead

    def get(self, lead_id: int) -> Lead | None:
        m = self._s.get(LeadModel, lead_id)
        return mappers.lead_to_entity(m) if m else None

    def update(self, lead: Lead) -> Lead:
        m = self._s.get(LeadModel, lead.id)
        if m is None:
            raise NotFoundError(f"Lead {lead.id} not found")
        mappers.lead_apply(m, lead)
        self._s.flush()
        return lead

    def list(self) -> list[Lead]:
        rows = self._s.scalars(select(LeadModel).order_by(LeadModel.id.desc()))
        return [mappers.lead_to_entity(m) for m in rows]


class SqlCustomerRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def add(self, customer: Customer) -> Customer:
        m = CustomerModel()
        mappers.customer_apply(m, customer)
        self._s.add(m)
        self._s.flush()
        customer.id = m.id
        return customer

    def get(self, customer_id: int) -> Customer | None:
        m = self._s.get(CustomerModel, customer_id)
        return mappers.customer_to_entity(m) if m else None

    def get_by_name(self, name: str) -> Customer | None:
        m = self._s.scalar(select(CustomerModel).where(CustomerModel.name == name.strip()))
        return mappers.customer_to_entity(m) if m else None


class SqlContractRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def add(self, contract: Contract) -> Contract:
        m = ContractModel()
        mappers.contract_apply(m, contract)
        self._s.add(m)
        self._s.flush()
        contract.id = m.id
        return contract

    def get(self, contract_id: int) -> Contract | None:
        m = self._s.get(ContractModel, contract_id)
        return mappers.contract_to_entity(m) if m else None

    def update(self, contract: Contract) -> Contract:
        m = self._s.get(ContractModel, contract.id)
        if m is None:
            raise NotFoundError(f"Contract {contract.id} not found")
        mappers.contract_apply(m, contract)
        self._s.flush()
        return contract

    def list(self) -> list[Contract]:
        rows = self._s.scalars(select(ContractModel).order_by(ContractModel.id.desc()))
        return [mappers.contract_to_entity(m) for m in rows]

    def list_reconcilable(self) -> list[Contract]:
        rows = self._s.scalars(
            select(ContractModel).where(
                ContractModel.status.in_(
                    [ContractStatus.SIGNED.value, ContractStatus.INVOICED.value]
                )
            )
        )
        return [mappers.contract_to_entity(m) for m in rows]


class SqlOutboxRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def add(self, event: OutboxEvent) -> OutboxEvent:
        m = OutboxEventModel()
        mappers.outbox_apply(m, event)
        self._s.add(m)
        self._s.flush()
        event.id = m.id
        return event

    def get(self, event_id: int) -> OutboxEvent | None:
        m = self._s.get(OutboxEventModel, event_id)
        return mappers.outbox_to_entity(m) if m else None

    def update(self, event: OutboxEvent) -> OutboxEvent:
        m = self._s.get(OutboxEventModel, event.id)
        if m is None:
            raise NotFoundError(f"Outbox event {event.id} not found")
        mappers.outbox_apply(m, event)
        self._s.flush()
        return event

    def _eligible(self, now: datetime, lease_cutoff: datetime | None):
        cutoff = mappers.to_db(now)
        pending_due = and_(
            OutboxEventModel.status == OutboxStatus.PENDING.value,
            or_(
                OutboxEventModel.next_retry_at.is_(None),
                OutboxEventModel.next_retry_at <= cutoff,
            ),
        )
        if lease_cutoff is None:
            return pending_due
        stuck = and_(
            OutboxEventModel.status == OutboxStatus.PROCESSING.value,
            OutboxEventModel.updated_at <= mappers.to_db(lease_cutoff),
        )
        return or_(pending_due, stuck)

    def fetch_due(
        self, now: datetime, lease_cutoff: datetime | None = None, limit: int = 20
    ) -> list[OutboxEvent]:
        rows = self._s.scalars(
            select(OutboxEventModel)
            .where(self._eligible(now, lease_cutoff))
            .order_by(OutboxEventModel.id)
            .limit(limit)
        )
        return [mappers.outbox_to_entity(m) for m in rows]

    def claim(self, event_id: int, now: datetime, lease_cutoff: datetime | None = None) -> bool:
        result = self._s.execute(
            update(OutboxEventModel)
            .where(OutboxEventModel.id == event_id, self._eligible(now, lease_cutoff))
            .values(status=OutboxStatus.PROCESSING.value, updated_at=mappers.to_db(now))
        )
        return result.rowcount == 1

    def find_by_contract(self, contract_id: int) -> list[OutboxEvent]:
        rows = self._s.scalars(
            select(OutboxEventModel).where(OutboxEventModel.contract_id == contract_id)
        )
        return [mappers.outbox_to_entity(m) for m in rows]


class SqlProcessedEventRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def exists(self, provider: str, event_id: str) -> bool:
        row = self._s.scalar(
            select(ProcessedEventModel.id).where(
                ProcessedEventModel.provider == provider,
                ProcessedEventModel.event_id == event_id,
            )
        )
        return row is not None

    def add(self, provider: str, event_id: str, now: datetime) -> None:
        # Use a savepoint so a concurrent duplicate (unique-constraint violation)
        # is absorbed as a no-op rather than poisoning the outer transaction.
        try:
            with self._s.begin_nested():
                self._s.add(
                    ProcessedEventModel(
                        provider=provider, event_id=event_id, created_at=mappers.to_db(now)
                    )
                )
                self._s.flush()
        except IntegrityError:
            pass

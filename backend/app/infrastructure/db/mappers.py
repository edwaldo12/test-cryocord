"""Translation between ORM rows and domain entities.

Datetimes are stored naive-UTC in the DB (portable across SQLite/Postgres) and
re-hydrated as timezone-aware UTC for the domain and API.
"""

from __future__ import annotations

from datetime import UTC, datetime

from app.domain.entities import Contract, Customer, Lead
from app.domain.enums import (
    ContractStatus,
    InvoiceStatus,
    LeadStage,
    OutboxStatus,
    PaymentStatus,
    SignatureStatus,
)
from app.domain.outbox import OutboxEvent
from app.infrastructure.db.models import (
    ContractModel,
    CustomerModel,
    LeadModel,
    OutboxEventModel,
)


def to_db(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(UTC)
    return dt.replace(tzinfo=None)


def from_db(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


# --- Lead --------------------------------------------------------------------

def lead_to_entity(m: LeadModel) -> Lead:
    return Lead(
        id=m.id,
        name=m.name,
        email=m.email,
        phone=m.phone,
        source=m.source,
        assigned_to=m.assigned_to,
        stage=LeadStage(m.stage),
        created_at=from_db(m.created_at),
        updated_at=from_db(m.updated_at),
    )


def lead_apply(m: LeadModel, e: Lead) -> None:
    m.name = e.name
    m.email = e.email
    m.phone = e.phone
    m.source = e.source
    m.assigned_to = e.assigned_to
    m.stage = e.stage.value
    m.created_at = to_db(e.created_at)
    m.updated_at = to_db(e.updated_at)


# --- Customer ----------------------------------------------------------------

def customer_to_entity(m: CustomerModel) -> Customer:
    return Customer(
        id=m.id,
        name=m.name,
        email=m.email,
        phone=m.phone,
        created_at=from_db(m.created_at),
        updated_at=from_db(m.updated_at),
    )


def customer_apply(m: CustomerModel, e: Customer) -> None:
    m.name = e.name
    m.email = e.email
    m.phone = e.phone
    m.created_at = to_db(e.created_at)
    m.updated_at = to_db(e.updated_at)


# --- Contract ----------------------------------------------------------------

def contract_to_entity(m: ContractModel) -> Contract:
    return Contract(
        id=m.id,
        lead_id=m.lead_id,
        customer_id=m.customer_id,
        title=m.title,
        amount=m.amount,
        currency=m.currency,
        idempotency_key=m.idempotency_key,
        status=ContractStatus(m.status),
        signature_status=SignatureStatus(m.signature_status),
        invoice_status=InvoiceStatus(m.invoice_status),
        payment_status=PaymentStatus(m.payment_status),
        erpnext_invoice_id=m.erpnext_invoice_id,
        signed_at=from_db(m.signed_at),
        paid_amount=m.paid_amount,
        paid_at=from_db(m.paid_at),
        extra=dict(m.extra or {}),
        created_at=from_db(m.created_at),
        updated_at=from_db(m.updated_at),
    )


def contract_apply(m: ContractModel, e: Contract) -> None:
    m.lead_id = e.lead_id
    m.customer_id = e.customer_id
    m.title = e.title
    m.amount = e.amount
    m.currency = e.currency
    m.idempotency_key = e.idempotency_key
    m.status = e.status.value
    m.signature_status = e.signature_status.value
    m.invoice_status = e.invoice_status.value
    m.payment_status = e.payment_status.value
    m.erpnext_invoice_id = e.erpnext_invoice_id
    m.signed_at = to_db(e.signed_at)
    m.paid_amount = e.paid_amount
    m.paid_at = to_db(e.paid_at)
    m.extra = e.extra
    m.created_at = to_db(e.created_at)
    m.updated_at = to_db(e.updated_at)


# --- Outbox ------------------------------------------------------------------

def outbox_to_entity(m: OutboxEventModel) -> OutboxEvent:
    return OutboxEvent(
        id=m.id,
        type=m.type,
        contract_id=m.contract_id,
        status=OutboxStatus(m.status),
        attempts=m.attempts,
        max_attempts=m.max_attempts,
        next_retry_at=from_db(m.next_retry_at),
        last_error=m.last_error,
        payload=dict(m.payload or {}),
        created_at=from_db(m.created_at),
        updated_at=from_db(m.updated_at),
    )


def outbox_apply(m: OutboxEventModel, e: OutboxEvent) -> None:
    m.type = e.type
    m.contract_id = e.contract_id
    m.status = e.status.value
    m.attempts = e.attempts
    m.max_attempts = e.max_attempts
    m.next_retry_at = to_db(e.next_retry_at)
    m.last_error = e.last_error
    m.payload = e.payload
    m.created_at = to_db(e.created_at)
    m.updated_at = to_db(e.updated_at)

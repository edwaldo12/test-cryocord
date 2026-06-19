"""Domain aggregates that own the business rules.

Plain Python objects with no persistence/HTTP/framework code. Effects that need
the outside world (time, id generation) are passed in so the entities stay pure
and deterministic under test.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from app.domain.enums import (
    ContractStatus,
    InvoiceStatus,
    LeadStage,
    PaymentStatus,
    SignatureStatus,
)
from app.domain.errors import (
    InvalidContractTransition,
    InvalidStageTransition,
    ValidationError,
)
from app.domain.state_machine import (
    can_manually_set_stage,
    is_forward_stage,
    is_forward_status,
)


@dataclass
class Lead:
    """A sales prospect moving through the pipeline."""

    name: str
    email: str | None
    phone: str | None
    source: str | None
    assigned_to: str | None
    stage: LeadStage = LeadStage.NEW
    id: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @staticmethod
    def create(
        *,
        name: str,
        email: str | None,
        phone: str | None,
        source: str | None,
        assigned_to: str | None,
        now: datetime,
    ) -> Lead:
        if not name or not name.strip():
            raise ValidationError("Lead name is required")
        return Lead(
            name=name.strip(),
            email=email,
            phone=phone,
            source=source,
            assigned_to=assigned_to,
            stage=LeadStage.NEW,
            created_at=now,
            updated_at=now,
        )

    def change_stage_manually(self, target: LeadStage, now: datetime) -> None:
        if not can_manually_set_stage(self.stage, target):
            raise InvalidStageTransition(
                f"Cannot manually move lead from {self.stage} to {target}. "
                "Allowed manual targets are CONTACTED, QUALIFIED, NEGOTIATION as a forward move."
            )
        self.stage = target
        self.updated_at = now

    def advance_to(self, target: LeadStage, now: datetime) -> bool:
        """System-driven forward advance. Idempotent; returns True only if it moved."""
        if not is_forward_stage(self.stage, target):
            return False
        self.stage = target
        self.updated_at = now
        return True


@dataclass
class Customer:
    """A contact/account a contract is billed to."""

    name: str
    email: str | None = None
    phone: str | None = None
    id: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @staticmethod
    def create(
        *, name: str, email: str | None = None, phone: str | None = None, now: datetime
    ) -> Customer:
        if not name or not name.strip():
            raise ValidationError("Customer name is required")
        return Customer(
            name=name.strip(), email=email, phone=phone, created_at=now, updated_at=now
        )


@dataclass
class Contract:
    """Central aggregate: owns the contract lifecycle plus the mirrored ERPNext
    invoice reference and payment state."""

    lead_id: int
    customer_id: int
    title: str
    amount: Decimal
    currency: str
    idempotency_key: str
    status: ContractStatus = ContractStatus.DRAFT
    signature_status: SignatureStatus = SignatureStatus.PENDING
    invoice_status: InvoiceStatus = InvoiceStatus.NONE
    payment_status: PaymentStatus = PaymentStatus.UNPAID
    erpnext_invoice_id: str | None = None
    signed_at: datetime | None = None
    id: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    paid_amount: Decimal | None = None
    paid_at: datetime | None = None
    extra: dict = field(default_factory=dict)

    @staticmethod
    def create(
        *,
        lead_id: int,
        customer_id: int,
        title: str,
        amount: Decimal,
        currency: str,
        idempotency_key: str,
        now: datetime,
    ) -> Contract:
        if not title or not title.strip():
            raise ValidationError("Contract title is required")
        if amount is None or amount <= 0:
            raise ValidationError("Contract amount must be greater than zero")
        if not currency or len(currency) != 3:
            raise ValidationError("Currency must be a 3-letter ISO code, e.g. MYR")
        return Contract(
            lead_id=lead_id,
            customer_id=customer_id,
            title=title.strip(),
            amount=amount,
            currency=currency.upper(),
            idempotency_key=idempotency_key,
            created_at=now,
            updated_at=now,
        )

    def mark_sent_for_signature(self, now: datetime) -> None:
        if self.signature_status == SignatureStatus.SIGNED:
            return
        self.signature_status = SignatureStatus.SENT
        self.updated_at = now

    def sign(self, now: datetime) -> bool:
        """Mark signed. Returns True only on the first transition so the caller
        enqueues exactly one invoice job; a duplicate signing returns False."""
        if self.status != ContractStatus.DRAFT:
            return False
        self.status = ContractStatus.SIGNED
        self.signature_status = SignatureStatus.SIGNED
        self.signed_at = now
        self.updated_at = now
        return True

    def can_create_invoice(self) -> bool:
        return (
            self.status == ContractStatus.SIGNED
            and self.erpnext_invoice_id is None
            and self.invoice_status
            in (InvoiceStatus.NONE, InvoiceStatus.PENDING, InvoiceStatus.FAILED)
        )

    def begin_invoice(self, now: datetime) -> None:
        if self.invoice_status == InvoiceStatus.CREATED:
            raise InvalidContractTransition("Invoice already created for this contract")
        self.invoice_status = InvoiceStatus.PENDING
        self.updated_at = now

    def mark_invoice_created(self, erpnext_invoice_id: str, now: datetime) -> bool:
        """Store the ERPNext invoice id back. Idempotent; False if one already exists."""
        if self.erpnext_invoice_id is not None:
            return False
        if not erpnext_invoice_id:
            raise ValidationError("ERPNext invoice id is required")
        self.erpnext_invoice_id = erpnext_invoice_id
        self.invoice_status = InvoiceStatus.CREATED
        # If the payment already settled (webhook arrived before invoicing),
        # promote straight to PAID; otherwise advance to INVOICED.
        target = (
            ContractStatus.PAID
            if self.payment_status == PaymentStatus.PAID
            else ContractStatus.INVOICED
        )
        if is_forward_status(self.status, target):
            self.status = target
        self.updated_at = now
        return True

    def mark_invoice_failed(self, now: datetime) -> None:
        if self.invoice_status == InvoiceStatus.CREATED:
            return
        self.invoice_status = InvoiceStatus.FAILED
        self.updated_at = now

    def mark_paid(
        self,
        now: datetime,
        *,
        amount: Decimal | None = None,
        provider_event_id: str | None = None,
    ) -> bool:
        """Reflect a payment into the CRM. Idempotent and never creates an invoice."""
        if self.payment_status == PaymentStatus.PAID:
            return False
        self.payment_status = PaymentStatus.PAID
        self.paid_amount = amount if amount is not None else self.amount
        self.paid_at = now
        if provider_event_id:
            self.extra = {**self.extra, "payment_event_id": provider_event_id}
        if self.status == ContractStatus.INVOICED:
            self.status = ContractStatus.PAID
        self.updated_at = now
        return True

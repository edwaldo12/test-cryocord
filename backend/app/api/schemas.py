"""HTTP request/response models. Pydantic enforces required fields and types,
which is how "missing required fields" is rejected with a clear 422."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_serializer

from app.domain.enums import (
    ContractStatus,
    InvoiceStatus,
    LeadStage,
    PaymentStatus,
    SignatureStatus,
)

# --- Leads -------------------------------------------------------------------

class LeadCreate(BaseModel):
    name: str = Field(min_length=1, examples=["John Tan"])
    email: EmailStr | None = Field(default=None, examples=["john@example.com"])
    phone: str | None = Field(default=None, examples=["+60123456789"])
    source: str | None = Field(default=None, examples=["website"])
    assigned_to: str | None = Field(default=None, examples=["salesperson_1"])


class LeadStageUpdate(BaseModel):
    stage: LeadStage = Field(examples=[LeadStage.NEGOTIATION])


class LeadResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str | None
    phone: str | None
    source: str | None
    assigned_to: str | None
    stage: LeadStage
    created_at: datetime
    updated_at: datetime


# --- Contracts ---------------------------------------------------------------

class ContractCreate(BaseModel):
    lead_id: int = Field(examples=[1])
    customer_name: str = Field(min_length=1, examples=["John Tan"])
    contract_title: str = Field(min_length=1, examples=["Service Package A"])
    amount: Decimal = Field(gt=0, examples=[50000])
    currency: str = Field(min_length=3, max_length=3, examples=["MYR"])
    customer_email: EmailStr | None = None


class ContractResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    lead_id: int
    customer_id: int
    title: str
    amount: Decimal
    currency: str
    status: ContractStatus
    signature_status: SignatureStatus
    invoice_status: InvoiceStatus
    payment_status: PaymentStatus
    erpnext_invoice_id: str | None
    signed_at: datetime | None
    paid_amount: Decimal | None
    paid_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @field_serializer("amount", "paid_amount")
    def _money(self, value: Decimal | None) -> float | None:
        return float(value) if value is not None else None


# --- Webhooks ----------------------------------------------------------------

class EsignatureWebhook(BaseModel):
    contract_id: int = Field(examples=[1])
    signature_status: SignatureStatus = Field(examples=[SignatureStatus.SIGNED])
    provider_event_id: str = Field(min_length=1, examples=["esign_event_001"])


class PaymentWebhook(BaseModel):
    contract_id: int = Field(examples=[1])
    payment_status: PaymentStatus = Field(examples=[PaymentStatus.PAID])
    amount: Decimal | None = Field(default=None, examples=[50000])
    currency: str | None = Field(default=None, examples=["MYR"])
    provider_event_id: str = Field(min_length=1, examples=["payment_event_001"])


# --- Provider sandbox responses ----------------------------------------------

class SendForSignatureResponse(BaseModel):
    envelope_id: str
    signing_url: str
    provider_event_id: str
    contract: ContractResponse


class CreatePaymentResponse(BaseModel):
    intent_id: str
    payment_url: str
    provider_event_id: str
    contract: ContractResponse


# --- Misc --------------------------------------------------------------------

class ReconcileResponse(BaseModel):
    scanned: int
    recovered_invoices: int
    requeued_jobs: int
    payments_synced: int
    errors: list[str]


class HealthResponse(BaseModel):
    status: str
    erpnext_mode: str
    erpnext_reachable: bool


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody

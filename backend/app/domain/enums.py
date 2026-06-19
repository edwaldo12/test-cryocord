"""Lifecycle vocabulary for the CRM, persisted and serialized as plain strings."""

from __future__ import annotations

from enum import StrEnum


class LeadStage(StrEnum):
    """Sales pipeline stage.

    NEW..NEGOTIATION are set by sales users; CONTRACT_CREATED..PAID are advanced
    automatically as the linked contract moves through its lifecycle.
    """

    NEW = "NEW"
    CONTACTED = "CONTACTED"
    QUALIFIED = "QUALIFIED"
    NEGOTIATION = "NEGOTIATION"
    CONTRACT_CREATED = "CONTRACT_CREATED"
    SIGNED = "SIGNED"
    INVOICED = "INVOICED"
    PAID = "PAID"


class ContractStatus(StrEnum):
    DRAFT = "DRAFT"
    SIGNED = "SIGNED"
    INVOICED = "INVOICED"
    PAID = "PAID"


class SignatureStatus(StrEnum):
    PENDING = "PENDING"
    SENT = "SENT"
    SIGNED = "SIGNED"
    DECLINED = "DECLINED"


class InvoiceStatus(StrEnum):
    """ERPNext Sales Invoice side-effect status.

    NONE: not attempted · PENDING: queued/in-flight · CREATED: id stored back ·
    FAILED: retries exhausted, awaiting manual retry.
    """

    NONE = "NONE"
    PENDING = "PENDING"
    CREATED = "CREATED"
    FAILED = "FAILED"


class PaymentStatus(StrEnum):
    UNPAID = "UNPAID"
    PAID = "PAID"


class OutboxStatus(StrEnum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    DONE = "DONE"
    FAILED = "FAILED"

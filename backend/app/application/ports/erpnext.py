"""The ERPNext boundary.

A single coarse-grained port keeps ERPNext's document model (Customer, Item,
Sales Invoice, submit semantics) entirely inside the adapter. Two
implementations exist: a real REST adapter and an in-memory mock, selected by
``ERPNEXT_MODE``.

Errors carry a ``retriable`` flag so the outbox worker knows whether a retry
could ever succeed (transport/5xx) or whether the failure is permanent (4xx,
bad data) and should fail fast.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True)
class InvoiceRequest:
    customer_name: str
    title: str
    amount: Decimal
    currency: str
    reference: str  # idempotency reference, stamped onto the invoice (po_no)
    customer_email: str | None = None


@dataclass(frozen=True)
class InvoiceResult:
    invoice_id: str
    status: str  # ERPNext-side status, e.g. "Draft", "Unpaid", "Paid"
    grand_total: Decimal | None = None
    outstanding_amount: Decimal | None = None


class ERPNextError(Exception):
    retriable: bool = False

    def __init__(self, message: str, *, retriable: bool = False) -> None:
        super().__init__(message)
        self.message = message
        self.retriable = retriable


class ERPNextUnavailableError(ERPNextError):
    """ERPNext could not be reached (DNS/connection/timeout/5xx). Retriable."""

    def __init__(self, message: str) -> None:
        super().__init__(message, retriable=True)


class ERPNextResponseError(ERPNextError):
    """ERPNext returned a non-success response. Retriable only for 5xx."""

    def __init__(self, message: str, *, retriable: bool = False) -> None:
        super().__init__(message, retriable=retriable)


class ERPNextPort(Protocol):
    def health(self) -> bool: ...

    def create_sales_invoice(self, request: InvoiceRequest) -> InvoiceResult:
        """Create (or return the already-created) Sales Invoice idempotently.

        Implementations must search for an existing invoice carrying
        ``request.reference`` before creating a new one, so a retry after a lost
        response does not produce a duplicate.
        """
        ...

    def find_invoice_by_reference(self, reference: str) -> InvoiceResult | None: ...

    def get_invoice(self, invoice_id: str) -> InvoiceResult | None: ...

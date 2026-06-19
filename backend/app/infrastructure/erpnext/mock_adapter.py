"""In-memory ERPNext stand-in for tests and offline/local runs.

Mirrors the real adapter's contract: invoice creation is idempotent on the
reference, and invoices can be marked paid to exercise reconciliation. It is NOT
a substitute for the real integration — ``ERPNEXT_MODE=real`` targets a live
instance; this exists so the system is always runnable and fully testable.
"""

from __future__ import annotations

import threading
from decimal import Decimal

from app.application.ports.erpnext import InvoiceRequest, InvoiceResult


class MockERPNext:
    def __init__(self, *, year: int = 2026) -> None:
        self._lock = threading.Lock()
        self._counter = 0
        self._year = year
        self._by_id: dict[str, InvoiceResult] = {}
        self._ref_to_id: dict[str, str] = {}
        self.available = True  # flip to False in tests to simulate downtime

    def health(self) -> bool:
        return self.available

    def create_sales_invoice(self, request: InvoiceRequest) -> InvoiceResult:
        from app.application.ports.erpnext import ERPNextUnavailableError

        if not self.available:
            raise ERPNextUnavailableError("mock ERPNext is unavailable")
        with self._lock:
            existing_id = self._ref_to_id.get(request.reference)
            if existing_id is not None:
                return self._by_id[existing_id]

            self._counter += 1
            invoice_id = f"ACC-SINV-{self._year}-{self._counter:05d}"
            result = InvoiceResult(
                invoice_id=invoice_id,
                status="Unpaid",
                grand_total=request.amount,
                outstanding_amount=request.amount,
            )
            self._by_id[invoice_id] = result
            self._ref_to_id[request.reference] = invoice_id
            return result

    def find_invoice_by_reference(self, reference: str) -> InvoiceResult | None:
        with self._lock:
            invoice_id = self._ref_to_id.get(reference)
            return self._by_id.get(invoice_id) if invoice_id else None

    def get_invoice(self, invoice_id: str) -> InvoiceResult | None:
        with self._lock:
            return self._by_id.get(invoice_id)

    # --- test/demo helpers ---------------------------------------------------

    def mark_paid(self, invoice_id: str) -> None:
        with self._lock:
            current = self._by_id.get(invoice_id)
            if current is not None:
                self._by_id[invoice_id] = InvoiceResult(
                    invoice_id=invoice_id,
                    status="Paid",
                    grand_total=current.grand_total,
                    outstanding_amount=Decimal("0"),
                )

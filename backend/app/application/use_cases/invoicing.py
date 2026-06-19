"""Outbox worker: turns CREATE_INVOICE jobs into ERPNext Sales Invoices.

Each job is processed in three phases so a slow/failing ERPNext never holds a DB
transaction open:

1. **claim**   — atomically transition the job to PROCESSING (safe for multiple
   workers; also reclaims jobs stuck past the lease, e.g. a crashed worker);
2. **work**    — call ERPNext with no transaction held;
3. **persist** — store the invoice id back / schedule a retry / fail permanently.

ERPNext creation is idempotent on its side (search by reference before insert),
so phase 2 retries after a lost response cannot create duplicate invoices.
"""

from __future__ import annotations

from datetime import timedelta

from app.application.ports.clock import Clock
from app.application.ports.erpnext import ERPNextError, ERPNextPort, InvoiceRequest
from app.application.types import UowFactory
from app.domain.enums import ContractStatus, LeadStage


class ProcessInvoiceOutbox:
    def __init__(
        self,
        uow_factory: UowFactory,
        clock: Clock,
        erpnext: ERPNextPort,
        *,
        batch_size: int = 20,
        backoff_base_seconds: float = 5.0,
        backoff_factor: float = 3.0,
        backoff_max_seconds: float = 600.0,
        lease_seconds: float = 60.0,
    ) -> None:
        self._uow_factory = uow_factory
        self._clock = clock
        self._erpnext = erpnext
        self._batch_size = batch_size
        self._base = backoff_base_seconds
        self._factor = backoff_factor
        self._max = backoff_max_seconds
        self._lease = lease_seconds

    def run_once(self) -> int:
        """Process all currently-eligible jobs. Returns how many were handled."""
        now = self._clock.now()
        lease_cutoff = now - timedelta(seconds=self._lease)
        with self._uow_factory() as uow:
            due_ids = [
                e.id for e in uow.outbox.fetch_due(now, lease_cutoff, self._batch_size)
            ]
        return sum(1 for event_id in due_ids if self._process_one(event_id))

    def _backoff(self, attempts: int) -> timedelta:
        return timedelta(seconds=min(self._max, self._base * (self._factor**attempts)))

    def _process_one(self, event_id: int) -> bool:
        request = self._claim(event_id)
        if request is None:
            return False
        try:
            result = self._erpnext.create_sales_invoice(request)
        except ERPNextError as exc:
            self._handle_failure(event_id, exc)
            return True
        self._persist_success(event_id, result.invoice_id)
        return True

    def _claim(self, event_id: int) -> InvoiceRequest | None:
        now = self._clock.now()
        lease_cutoff = now - timedelta(seconds=self._lease)
        with self._uow_factory() as uow:
            if not uow.outbox.claim(event_id, now, lease_cutoff):
                return None  # another worker won it, or it is not eligible

            event = uow.outbox.get(event_id)
            contract = uow.contracts.get(event.contract_id)
            if contract is None:
                event.mark_failed(error="contract no longer exists", now=now)
                uow.outbox.update(event)
                uow.commit()
                return None
            if not contract.can_create_invoice():
                # Already invoiced or not eligible -> nothing to do (idempotent).
                event.mark_done(now)
                uow.outbox.update(event)
                uow.commit()
                return None

            customer = uow.customers.get(contract.customer_id)
            request = InvoiceRequest(
                customer_name=customer.name if customer else "Customer",
                customer_email=customer.email if customer else None,
                title=contract.title,
                amount=contract.amount,
                currency=contract.currency,
                reference=contract.idempotency_key,
            )
            uow.commit()  # persist the PROCESSING claim
            return request

    def _handle_failure(self, event_id: int, exc: ERPNextError) -> None:
        now = self._clock.now()
        with self._uow_factory() as uow:
            event = uow.outbox.get(event_id)
            if event is None:
                return
            exhausted = (event.attempts + 1) >= event.max_attempts
            if exhausted or not exc.retriable:
                event.mark_failed(error=str(exc), now=now)
                contract = uow.contracts.get(event.contract_id)
                if contract is not None:
                    contract.mark_invoice_failed(now)
                    uow.contracts.update(contract)
            else:
                event.schedule_retry(
                    next_retry_at=now + self._backoff(event.attempts),
                    error=str(exc),
                    now=now,
                )
            uow.outbox.update(event)
            uow.commit()

    def _persist_success(self, event_id: int, invoice_id: str) -> None:
        now = self._clock.now()
        with self._uow_factory() as uow:
            event = uow.outbox.get(event_id)
            if event is None:
                return
            contract = uow.contracts.get(event.contract_id)
            if contract is not None:
                contract.mark_invoice_created(invoice_id, now)
                uow.contracts.update(contract)
                lead = uow.leads.get(contract.lead_id)
                if lead is not None:
                    # Promote straight to PAID if payment already settled out of order.
                    target = (
                        LeadStage.PAID
                        if contract.status == ContractStatus.PAID
                        else LeadStage.INVOICED
                    )
                    if lead.advance_to(target, now):
                        uow.leads.update(lead)
            event.mark_done(now)
            uow.outbox.update(event)
            uow.commit()

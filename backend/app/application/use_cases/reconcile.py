"""Reconciliation between the CRM and ERPNext.

Closes the gaps that retries alone cannot:

* an invoice ERPNext created but whose response the CRM never received
  (recovered by searching ERPNext for the contract's reference);
* a signed contract with no in-flight invoice job (re-queued);
* a payment settled in ERPNext that the CRM has not mirrored yet.

Runs on a schedule and is also exposed as POST /admin/reconcile.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.application.ports.clock import Clock
from app.application.ports.erpnext import ERPNextError, ERPNextPort
from app.application.types import UowFactory
from app.domain.enums import ContractStatus, InvoiceStatus, LeadStage, PaymentStatus
from app.domain.outbox import CREATE_INVOICE, OutboxEvent, OutboxStatus


@dataclass
class ReconcileReport:
    scanned: int = 0
    recovered_invoices: int = 0
    requeued_jobs: int = 0
    payments_synced: int = 0
    errors: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "scanned": self.scanned,
            "recovered_invoices": self.recovered_invoices,
            "requeued_jobs": self.requeued_jobs,
            "payments_synced": self.payments_synced,
            "errors": self.errors,
        }


class Reconcile:
    def __init__(
        self, uow_factory: UowFactory, clock: Clock, erpnext: ERPNextPort, *, max_attempts: int = 5
    ) -> None:
        self._uow_factory = uow_factory
        self._clock = clock
        self._erpnext = erpnext
        self._max_attempts = max_attempts

    def execute(self) -> ReconcileReport:
        report = ReconcileReport()
        with self._uow_factory() as uow:
            contract_ids = [c.id for c in uow.contracts.list_reconcilable()]
        report.scanned = len(contract_ids)
        for contract_id in contract_ids:
            try:
                self._reconcile_one(contract_id, report)
            except ERPNextError as exc:
                report.errors.append(f"contract {contract_id}: {exc}")
        return report

    def _reconcile_one(self, contract_id: int, report: ReconcileReport) -> None:
        now = self._clock.now()
        with self._uow_factory() as uow:
            contract = uow.contracts.get(contract_id)
            if contract is None:
                return

            if contract.erpnext_invoice_id is None and contract.status == ContractStatus.SIGNED:
                found = self._erpnext.find_invoice_by_reference(contract.idempotency_key)
                if found is not None:
                    contract.mark_invoice_created(found.invoice_id, now)
                    uow.contracts.update(contract)
                    lead = uow.leads.get(contract.lead_id)
                    if lead is not None and lead.advance_to(LeadStage.INVOICED, now):
                        uow.leads.update(lead)
                    report.recovered_invoices += 1
                elif contract.invoice_status == InvoiceStatus.FAILED:
                    self._requeue(uow, contract_id, now)
                    report.requeued_jobs += 1

            unpaid = contract.payment_status == PaymentStatus.UNPAID
            if contract.erpnext_invoice_id is not None and unpaid:
                remote = self._erpnext.get_invoice(contract.erpnext_invoice_id)
                if remote is not None and _is_paid(remote.status):
                    contract.mark_paid(now, amount=remote.grand_total)
                    uow.contracts.update(contract)
                    if contract.status == ContractStatus.PAID:
                        lead = uow.leads.get(contract.lead_id)
                        if lead is not None and lead.advance_to(LeadStage.PAID, now):
                            uow.leads.update(lead)
                    report.payments_synced += 1

            uow.commit()

    def _requeue(self, uow, contract_id: int, now) -> None:
        jobs = [
            e
            for e in uow.outbox.find_by_contract(contract_id)
            if e.type == CREATE_INVOICE and e.status != OutboxStatus.DONE
        ]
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


def _is_paid(status: str | None) -> bool:
    # Require ERPNext's explicit "Paid" status. Inferring payment from
    # outstanding<=0 is unsafe: an unsubmitted (Draft) invoice also reports 0.
    return status is not None and status.lower() == "paid"

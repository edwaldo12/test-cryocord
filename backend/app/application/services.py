"""Cross-use-case domain orchestration shared by the manual-sign and webhook paths."""

from __future__ import annotations

from datetime import datetime

from app.application.ports.unit_of_work import UnitOfWork
from app.domain.entities import Contract
from app.domain.enums import LeadStage
from app.domain.outbox import OutboxEvent


def complete_signing(
    uow: UnitOfWork, contract: Contract, *, now: datetime, max_attempts: int
) -> bool:
    """Apply a signing to a contract and, only on the first transition, advance the
    lead and enqueue the invoice job in the same transaction.

    Returns True if this call actually signed the contract (so callers can avoid
    double side effects on duplicate events).
    """
    if not contract.sign(now):
        return False

    contract.begin_invoice(now)
    uow.contracts.update(contract)

    lead = uow.leads.get(contract.lead_id)
    if lead is not None and lead.advance_to(LeadStage.SIGNED, now):
        uow.leads.update(lead)

    uow.outbox.add(
        OutboxEvent.create_invoice_job(
            contract_id=contract.id, now=now, max_attempts=max_attempts
        )
    )
    return True

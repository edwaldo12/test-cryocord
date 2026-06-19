"""Outbox repository concurrency-safety: atomic claim + dedup savepoint."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.application.services import complete_signing
from app.domain.entities import Contract, Customer, Lead
from app.infrastructure.db.session import create_all, make_engine, make_session_factory
from app.infrastructure.db.unit_of_work import SqlUnitOfWork

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def _uow_factory(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'outbox.db'}")
    create_all(engine)
    sf = make_session_factory(engine)
    return lambda: SqlUnitOfWork(sf)


def _seed_job(uow_factory) -> int:
    with uow_factory() as uow:
        lead = uow.leads.add(
            Lead.create(name="A", email=None, phone=None, source=None, assigned_to=None, now=NOW)
        )
        customer = uow.customers.add(Customer.create(name="A", now=NOW))
        contract = uow.contracts.add(
            Contract.create(
                lead_id=lead.id, customer_id=customer.id, title="T",
                amount=Decimal("100"), currency="MYR", idempotency_key="k", now=NOW,
            )
        )
        complete_signing(uow, contract, now=NOW, max_attempts=5)
        uow.commit()
        return uow.outbox.find_by_contract(contract.id)[0].id


def test_claim_is_won_by_exactly_one_caller(tmp_path):
    uow_factory = _uow_factory(tmp_path)
    job_id = _seed_job(uow_factory)

    def claim() -> bool:
        with uow_factory() as uow:
            won = uow.outbox.claim(job_id, NOW)
            uow.commit()
            return won

    assert claim() is True  # first wins
    assert claim() is False  # already PROCESSING, not stuck -> not eligible


def test_stuck_processing_job_is_reclaimed_after_lease(tmp_path):
    uow_factory = _uow_factory(tmp_path)
    job_id = _seed_job(uow_factory)

    with uow_factory() as uow:
        assert uow.outbox.claim(job_id, NOW) is True  # now PROCESSING
        uow.commit()

    later = NOW + timedelta(seconds=120)
    lease_cutoff = later - timedelta(seconds=60)
    with uow_factory() as uow:
        due = uow.outbox.fetch_due(later, lease_cutoff)
        assert [e.id for e in due] == [job_id]  # surfaced as stuck
        assert uow.outbox.claim(job_id, later, lease_cutoff) is True  # reclaimed
        uow.commit()


def test_processed_event_duplicate_insert_is_absorbed(tmp_path):
    uow_factory = _uow_factory(tmp_path)
    with uow_factory() as uow:
        uow.processed_events.add("esignature", "evt-1", NOW)
        uow.processed_events.add("esignature", "evt-1", NOW)  # would violate unique
        assert uow.processed_events.exists("esignature", "evt-1")
        uow.commit()

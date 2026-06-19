from __future__ import annotations

from decimal import Decimal

from app.application.ports.erpnext import ERPNextUnavailableError
from app.application.services import complete_signing
from app.application.use_cases.invoicing import ProcessInvoiceOutbox
from app.domain.entities import Contract, Customer, Lead
from app.domain.enums import InvoiceStatus, OutboxStatus
from app.infrastructure.db.session import create_all, make_engine, make_session_factory
from app.infrastructure.db.unit_of_work import SqlUnitOfWork
from app.infrastructure.erpnext.mock_adapter import MockERPNext
from tests.conftest import FakeClock


class AlwaysDownERPNext:
    def health(self) -> bool:
        return False

    def create_sales_invoice(self, request):
        raise ERPNextUnavailableError("ERPNext is down")

    def find_invoice_by_reference(self, reference):
        return None

    def get_invoice(self, invoice_id):
        return None


def _make_uow_factory(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'worker.db'}")
    create_all(engine)
    session_factory = make_session_factory(engine)
    return lambda: SqlUnitOfWork(session_factory)


def _seed_signed_contract(uow_factory, clock) -> int:
    now = clock.now()
    with uow_factory() as uow:
        lead = uow.leads.add(
            Lead.create(name="A", email=None, phone=None, source=None, assigned_to=None, now=now)
        )
        customer = uow.customers.add(Customer.create(name="A", now=now))
        contract = uow.contracts.add(
            Contract.create(
                lead_id=lead.id,
                customer_id=customer.id,
                title="T",
                amount=Decimal("100"),
                currency="MYR",
                idempotency_key="key-1",
                now=now,
            )
        )
        complete_signing(uow, contract, now=now, max_attempts=3)
        uow.commit()
        return contract.id


def test_erpnext_down_retries_then_fails_then_recovers(tmp_path):
    clock = FakeClock()
    uow_factory = _make_uow_factory(tmp_path)
    cid = _seed_signed_contract(uow_factory, clock)

    down = ProcessInvoiceOutbox(
        uow_factory, clock, AlwaysDownERPNext(),
        backoff_base_seconds=1, backoff_factor=1, backoff_max_seconds=1,
    )
    for _ in range(3):  # max_attempts=3 -> three failed attempts
        down.run_once()
        clock.advance(2)

    with uow_factory() as uow:
        contract = uow.contracts.get(cid)
        job = uow.outbox.find_by_contract(cid)[0]
    assert contract.invoice_status == InvoiceStatus.FAILED
    assert contract.erpnext_invoice_id is None
    assert job.status == OutboxStatus.FAILED
    assert job.attempts == 3

    # Recovery: ERPNext is back and the failed job is re-armed (retry endpoint path).
    with uow_factory() as uow:
        job = uow.outbox.find_by_contract(cid)[0]
        job.reset_for_retry(clock.now())
        uow.outbox.update(job)
        contract = uow.contracts.get(cid)
        contract.begin_invoice(clock.now())
        uow.contracts.update(contract)
        uow.commit()

    up = ProcessInvoiceOutbox(uow_factory, clock, MockERPNext())
    up.run_once()

    with uow_factory() as uow:
        contract = uow.contracts.get(cid)
        job = uow.outbox.find_by_contract(cid)[0]
    assert contract.invoice_status == InvoiceStatus.CREATED
    assert contract.erpnext_invoice_id is not None
    assert job.status == OutboxStatus.DONE


def test_non_retriable_error_fails_immediately(tmp_path):
    from app.application.ports.erpnext import ERPNextResponseError

    class RejectingERPNext(AlwaysDownERPNext):
        def create_sales_invoice(self, request):
            raise ERPNextResponseError("bad request", retriable=False)

    clock = FakeClock()
    uow_factory = _make_uow_factory(tmp_path)
    cid = _seed_signed_contract(uow_factory, clock)

    proc = ProcessInvoiceOutbox(uow_factory, clock, RejectingERPNext())
    proc.run_once()

    with uow_factory() as uow:
        contract = uow.contracts.get(cid)
        job = uow.outbox.find_by_contract(cid)[0]
    assert contract.invoice_status == InvoiceStatus.FAILED
    assert job.status == OutboxStatus.FAILED
    assert job.attempts == 1  # no retries for a permanent error

from __future__ import annotations

from decimal import Decimal

from app.application.ports.erpnext import InvoiceRequest
from tests.conftest import create_signed_ready_contract


def _read_contract(container, contract_id):
    with container._uow() as uow:
        return uow.contracts.get(contract_id)


def test_reconcile_recovers_lost_invoice_response(api):
    """ERPNext created the invoice but the CRM never got the response."""
    client, container = api
    cid = create_signed_ready_contract(client)
    client.post(f"/contracts/{cid}/sign")  # job queued, invoice_status PENDING

    contract = _read_contract(container, cid)
    container.erpnext.create_sales_invoice(
        InvoiceRequest(
            customer_name="John Tan",
            title="Service Package A",
            amount=Decimal("50000"),
            currency="MYR",
            reference=contract.idempotency_key,
        )
    )  # invoice exists in ERPNext; CRM does not know yet

    report = client.post("/admin/reconcile").json()
    assert report["recovered_invoices"] == 1

    state = client.get(f"/contracts/{cid}").json()
    assert state["invoice_status"] == "CREATED"
    assert state["erpnext_invoice_id"] is not None


def test_reconcile_syncs_payment_from_erpnext(api):
    client, container = api
    cid = create_signed_ready_contract(client)
    client.post(f"/contracts/{cid}/sign")
    client.post("/admin/process-outbox")

    invoice_id = client.get(f"/contracts/{cid}").json()["erpnext_invoice_id"]
    container.erpnext.mark_paid(invoice_id)  # settled in ERPNext only

    report = client.post("/admin/reconcile").json()
    assert report["payments_synced"] == 1
    assert client.get(f"/contracts/{cid}").json()["payment_status"] == "PAID"

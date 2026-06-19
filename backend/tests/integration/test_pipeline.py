from __future__ import annotations

from tests.conftest import create_signed_ready_contract


def test_full_pipeline_lead_to_paid(api):
    client, container = api

    lead = client.post(
        "/leads",
        json={"name": "John Tan", "email": "john@example.com", "assigned_to": "sp_1"},
    ).json()
    assert lead["stage"] == "NEW"

    moved = client.patch(f"/leads/{lead['id']}/stage", json={"stage": "CONTACTED"})
    assert moved.json()["stage"] == "CONTACTED"
    client.patch(f"/leads/{lead['id']}/stage", json={"stage": "QUALIFIED"})
    client.patch(f"/leads/{lead['id']}/stage", json={"stage": "NEGOTIATION"})

    contract = client.post(
        "/contracts",
        json={
            "lead_id": lead["id"],
            "customer_name": "John Tan",
            "contract_title": "Service Package A",
            "amount": 50000,
            "currency": "MYR",
        },
    ).json()
    cid = contract["id"]
    assert contract["status"] == "DRAFT"
    # creating a contract advances the lead to CONTRACT_CREATED
    assert client.get(f"/leads/{lead['id']}").json()["stage"] == "CONTRACT_CREATED"

    signed = client.post(f"/contracts/{cid}/sign").json()
    assert signed["status"] == "SIGNED"
    assert signed["invoice_status"] == "PENDING"  # queued, not yet created

    assert client.post("/admin/process-outbox").json()["processed"] == 1

    final = client.get(f"/contracts/{cid}").json()
    assert final["status"] == "INVOICED"
    assert final["invoice_status"] == "CREATED"
    assert final["erpnext_invoice_id"] == "ACC-SINV-2026-00001"
    assert final["payment_status"] == "UNPAID"
    assert client.get(f"/leads/{lead['id']}").json()["stage"] == "INVOICED"

    paid = client.post(
        "/webhooks/payment",
        json={
            "contract_id": cid,
            "payment_status": "PAID",
            "amount": 50000,
            "currency": "MYR",
            "provider_event_id": "pay_evt_1",
        },
    ).json()
    assert paid["payment_status"] == "PAID"
    assert paid["status"] == "PAID"
    assert client.get(f"/leads/{lead['id']}").json()["stage"] == "PAID"


def test_invoice_created_only_when_contract_signed(api):
    client, container = api
    cid = create_signed_ready_contract(client)

    # not signed yet -> no job to process, no invoice
    assert client.post("/admin/process-outbox").json()["processed"] == 0
    state = client.get(f"/contracts/{cid}").json()
    assert state["invoice_status"] == "NONE"
    assert state["erpnext_invoice_id"] is None

    client.post(f"/contracts/{cid}/sign")
    client.post("/admin/process-outbox")
    assert client.get(f"/contracts/{cid}").json()["erpnext_invoice_id"] is not None


def test_duplicate_signing_creates_single_invoice(api):
    client, container = api
    cid = create_signed_ready_contract(client)

    client.post(f"/contracts/{cid}/sign")
    client.post(f"/contracts/{cid}/sign")  # duplicate
    client.post("/admin/process-outbox")
    client.post("/admin/process-outbox")

    assert container.erpnext._counter == 1  # exactly one ERPNext invoice created
    assert client.get(f"/contracts/{cid}").json()["erpnext_invoice_id"] == "ACC-SINV-2026-00001"


def test_payment_webhook_never_creates_second_invoice(api):
    client, container = api
    cid = create_signed_ready_contract(client)
    client.post(f"/contracts/{cid}/sign")
    client.post("/admin/process-outbox")
    assert container.erpnext._counter == 1

    client.post(
        "/webhooks/payment",
        json={"contract_id": cid, "payment_status": "PAID", "provider_event_id": "p1"},
    )
    client.post("/admin/process-outbox")
    assert container.erpnext._counter == 1  # unchanged


def test_duplicate_esignature_webhook_is_idempotent(api):
    client, container = api
    cid = create_signed_ready_contract(client)

    payload = {"contract_id": cid, "signature_status": "SIGNED", "provider_event_id": "esign_1"}
    client.post("/webhooks/esignature", json=payload)
    client.post("/webhooks/esignature", json=payload)  # duplicate delivery
    client.post("/admin/process-outbox")
    client.post("/admin/process-outbox")

    assert container.erpnext._counter == 1


def test_duplicate_payment_webhook_is_idempotent(api):
    client, _ = api
    cid = create_signed_ready_contract(client)
    client.post(f"/contracts/{cid}/sign")
    client.post("/admin/process-outbox")

    payload = {"contract_id": cid, "payment_status": "PAID", "provider_event_id": "p_dup"}
    first = client.post("/webhooks/payment", json=payload).json()
    second = client.post("/webhooks/payment", json=payload).json()
    assert first["payment_status"] == second["payment_status"] == "PAID"


def test_mock_esign_sandbox_auto_signs_and_invoices(api):
    client, container = api
    cid = create_signed_ready_contract(client)

    resp = client.post(f"/contracts/{cid}/send-for-signature").json()
    assert resp["signing_url"].startswith("https://esign.sandbox.local/sign/")
    assert resp["contract"]["status"] == "SIGNED"  # auto-callback signed it

    client.post("/admin/process-outbox")
    assert client.get(f"/contracts/{cid}").json()["erpnext_invoice_id"] is not None


def test_payment_before_invoice_becomes_consistent(api):
    """An out-of-order PAID webhook (before the invoice is created) must still end
    up fully PAID once the worker creates the invoice."""
    client, _ = api
    cid = create_signed_ready_contract(client)
    client.post(f"/contracts/{cid}/sign")  # queued; invoice not created yet

    paid = client.post(
        "/webhooks/payment",
        json={"contract_id": cid, "payment_status": "PAID", "provider_event_id": "early"},
    ).json()
    assert paid["payment_status"] == "PAID"
    assert paid["status"] == "SIGNED"  # not yet invoiced -> lifecycle not advanced

    client.post("/admin/process-outbox")  # invoice created now
    final = client.get(f"/contracts/{cid}").json()
    assert final["invoice_status"] == "CREATED"
    assert final["status"] == "PAID"  # promoted straight to PAID
    lead = client.get(f"/leads/{final['lead_id']}").json()
    assert lead["stage"] == "PAID"


def test_mock_payment_sandbox_marks_paid(api):
    client, _ = api
    cid = create_signed_ready_contract(client)
    client.post(f"/contracts/{cid}/sign")
    client.post("/admin/process-outbox")

    resp = client.post(f"/contracts/{cid}/create-payment").json()
    assert resp["payment_url"].startswith("https://pay.sandbox.local/pay/")
    assert resp["contract"]["payment_status"] == "PAID"
    assert resp["contract"]["status"] == "PAID"

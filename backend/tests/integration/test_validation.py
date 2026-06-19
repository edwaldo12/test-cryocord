from __future__ import annotations


def test_missing_lead_name_returns_422(api):
    client, _ = api
    assert client.post("/leads", json={}).status_code == 422


def test_contract_missing_fields_returns_422(api):
    client, _ = api
    assert client.post("/contracts", json={"lead_id": 1}).status_code == 422


def test_contract_non_positive_amount_returns_422(api):
    client, _ = api
    lead = client.post("/leads", json={"name": "X"}).json()
    resp = client.post(
        "/contracts",
        json={
            "lead_id": lead["id"],
            "customer_name": "X",
            "contract_title": "T",
            "amount": 0,
            "currency": "MYR",
        },
    )
    assert resp.status_code == 422


def test_contract_bad_currency_returns_422(api):
    client, _ = api
    lead = client.post("/leads", json={"name": "X"}).json()
    resp = client.post(
        "/contracts",
        json={
            "lead_id": lead["id"],
            "customer_name": "X",
            "contract_title": "T",
            "amount": 10,
            "currency": "RINGGIT",
        },
    )
    assert resp.status_code == 422


def test_contract_unknown_lead_returns_404(api):
    client, _ = api
    resp = client.post(
        "/contracts",
        json={
            "lead_id": 9999,
            "customer_name": "X",
            "contract_title": "T",
            "amount": 10,
            "currency": "MYR",
        },
    )
    assert resp.status_code == 404


def test_sign_unknown_contract_returns_404(api):
    client, _ = api
    assert client.post("/contracts/9999/sign").status_code == 404


def test_health_does_not_expose_secrets(api):
    client, _ = api
    body = client.get("/health").json()
    assert set(body.keys()) == {"status", "erpnext_mode", "erpnext_reachable"}
    assert "secret" not in str(body).lower()


def test_invalid_manual_stage_transition_returns_409(api):
    client, _ = api
    lead = client.post("/leads", json={"name": "X"}).json()
    ok = client.patch(f"/leads/{lead['id']}/stage", json={"stage": "QUALIFIED"})
    assert ok.status_code == 200
    # backward move is rejected
    resp = client.patch(f"/leads/{lead['id']}/stage", json={"stage": "CONTACTED"})
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "invalid_stage_transition"
    # system-owned stage cannot be set manually
    assert client.patch(f"/leads/{lead['id']}/stage", json={"stage": "SIGNED"}).status_code == 409


def test_payment_currency_mismatch_returns_422(api):
    from tests.conftest import create_signed_ready_contract

    client, _ = api
    cid = create_signed_ready_contract(client)
    client.post(f"/contracts/{cid}/sign")
    client.post("/admin/process-outbox")
    resp = client.post(
        "/webhooks/payment",
        json={
            "contract_id": cid,
            "payment_status": "PAID",
            "amount": 50000,
            "currency": "USD",
            "provider_event_id": "evt_mismatch",
        },
    )
    assert resp.status_code == 422

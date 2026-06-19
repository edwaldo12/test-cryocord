"""HTTP provider adapters that call the standalone Mock Providers server."""

from __future__ import annotations

import json
from decimal import Decimal

import httpx
import respx

from app.infrastructure.providers.http import HttpEsignProvider, HttpPaymentGateway

BASE = "http://mock-providers:9100"
CRM = "http://backend:8000"


@respx.mock
def test_http_esign_provider_calls_server_with_callback():
    route = respx.post(f"{BASE}/esign/send").mock(
        return_value=httpx.Response(
            200,
            json={
                "envelope_id": "env_1",
                "signing_url": "https://esign.sandbox.local/sign/env_1",
                "event_id": "esign_evt_1",
            },
        )
    )
    provider = HttpEsignProvider(BASE, CRM)
    envelope = provider.send_for_signature(contract_id=7, customer_name="John", title="Pkg A")

    assert envelope.envelope_id == "env_1"
    assert envelope.event_id == "esign_evt_1"
    sent = json.loads(route.calls.last.request.content)
    assert sent["callback_url"] == f"{CRM}/webhooks/esignature"
    assert sent["contract_id"] == 7


@respx.mock
def test_http_payment_gateway_calls_server_with_callback():
    route = respx.post(f"{BASE}/payment/charge").mock(
        return_value=httpx.Response(
            200,
            json={
                "intent_id": "pi_1",
                "payment_url": "https://pay.sandbox.local/pay/pi_1",
                "event_id": "pay_evt_1",
            },
        )
    )
    gateway = HttpPaymentGateway(BASE, CRM)
    intent = gateway.create_payment(
        contract_id=7, amount=Decimal("50000"), currency="MYR", customer_name="John"
    )

    assert intent.intent_id == "pi_1"
    sent = json.loads(route.calls.last.request.content)
    assert sent["callback_url"] == f"{CRM}/webhooks/payment"
    assert sent["amount"] == 50000.0
    assert sent["currency"] == "MYR"

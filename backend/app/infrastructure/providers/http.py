"""HTTP provider adapters that talk to the standalone Mock Providers server.

They implement the same ports as the in-process mocks but call a real service and
hand it the CRM's webhook callback URL, so the provider delivers the signed/paid
webhook back over the network. A real DocuSign/Stripe integration would implement
these same ports.
"""

from __future__ import annotations

from decimal import Decimal

import httpx

from app.application.ports.providers import PaymentIntent, SignatureEnvelope


class HttpEsignProvider:
    def __init__(self, base_url: str, crm_public_url: str, timeout: float = 10.0) -> None:
        self._base = base_url.rstrip("/")
        self._callback = f"{crm_public_url.rstrip('/')}/webhooks/esignature"
        self._timeout = timeout

    def send_for_signature(
        self, *, contract_id: int, customer_name: str, title: str
    ) -> SignatureEnvelope:
        resp = httpx.post(
            f"{self._base}/esign/send",
            json={
                "contract_id": contract_id,
                "customer_name": customer_name,
                "title": title,
                "callback_url": self._callback,
            },
            timeout=self._timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        return SignatureEnvelope(
            envelope_id=data["envelope_id"],
            signing_url=data["signing_url"],
            event_id=data["event_id"],
        )


class HttpPaymentGateway:
    def __init__(self, base_url: str, crm_public_url: str, timeout: float = 10.0) -> None:
        self._base = base_url.rstrip("/")
        self._callback = f"{crm_public_url.rstrip('/')}/webhooks/payment"
        self._timeout = timeout

    def create_payment(
        self, *, contract_id: int, amount: Decimal, currency: str, customer_name: str
    ) -> PaymentIntent:
        resp = httpx.post(
            f"{self._base}/payment/charge",
            json={
                "contract_id": contract_id,
                "amount": float(amount),
                "currency": currency,
                "callback_url": self._callback,
            },
            timeout=self._timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        return PaymentIntent(
            intent_id=data["intent_id"],
            payment_url=data["payment_url"],
            event_id=data["event_id"],
        )

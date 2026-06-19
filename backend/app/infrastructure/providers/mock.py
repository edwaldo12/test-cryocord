"""Mock e-signature and payment provider sandboxes.

Stand-ins for DocuSign-style and Stripe-style sandboxes. They mint envelope /
intent / event ids and signing / payment URLs the way a real provider would; the
use cases then drive the (idempotent) webhook callbacks. Swapping in a real
vendor means implementing the same ports — nothing else changes.
"""

from __future__ import annotations

from decimal import Decimal

from app.application.ports.id_generator import IdGenerator
from app.application.ports.providers import PaymentIntent, SignatureEnvelope


class MockEsignProvider:
    def __init__(
        self, id_generator: IdGenerator, base_url: str = "https://esign.sandbox.local"
    ) -> None:
        self._ids = id_generator
        self._base = base_url.rstrip("/")

    def send_for_signature(
        self, *, contract_id: int, customer_name: str, title: str
    ) -> SignatureEnvelope:
        envelope_id = f"env_{self._ids.new_id()[:16]}"
        return SignatureEnvelope(
            envelope_id=envelope_id,
            signing_url=f"{self._base}/sign/{envelope_id}",
            event_id=f"esign_evt_{self._ids.new_id()[:16]}",
        )


class MockPaymentGateway:
    def __init__(
        self, id_generator: IdGenerator, base_url: str = "https://pay.sandbox.local"
    ) -> None:
        self._ids = id_generator
        self._base = base_url.rstrip("/")

    def create_payment(
        self, *, contract_id: int, amount: Decimal, currency: str, customer_name: str
    ) -> PaymentIntent:
        intent_id = f"pi_{self._ids.new_id()[:16]}"
        return PaymentIntent(
            intent_id=intent_id,
            payment_url=f"{self._base}/pay/{intent_id}",
            event_id=f"pay_evt_{self._ids.new_id()[:16]}",
        )

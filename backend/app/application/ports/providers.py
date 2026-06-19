"""Ports for the e-signature and payment providers.

Real integrations (DocuSign, Stripe, ...) and the mock sandboxes both implement
these. Keeping them behind ports means the CRM flow never depends on a specific
vendor and the mocks are swapped in for tests/local runs.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True)
class SignatureEnvelope:
    envelope_id: str
    signing_url: str
    event_id: str


@dataclass(frozen=True)
class PaymentIntent:
    intent_id: str
    payment_url: str
    event_id: str


class EsignProvider(Protocol):
    def send_for_signature(
        self, *, contract_id: int, customer_name: str, title: str
    ) -> SignatureEnvelope: ...


class PaymentGateway(Protocol):
    def create_payment(
        self, *, contract_id: int, amount: Decimal, currency: str, customer_name: str
    ) -> PaymentIntent: ...

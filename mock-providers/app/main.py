"""Standalone mock provider sandboxes — e-signature + payment.

Simulates a DocuSign-style e-sign provider and a Stripe-style payment gateway over
real HTTP. The CRM calls these endpoints with a callback URL; the server replies
with an envelope/intent and then POSTs a signed/paid webhook back to the CRM — a
faithful end-to-end webhook round-trip, not an in-process shortcut.
"""

from __future__ import annotations

import asyncio
import os
import uuid
from contextlib import suppress

import httpx
from fastapi import BackgroundTasks, FastAPI
from pydantic import BaseModel

CALLBACK_DELAY_SECONDS = float(os.getenv("CALLBACK_DELAY_SECONDS", "0.5"))

app = FastAPI(title="Mock Provider Sandboxes", version="1.0.0")


class EsignRequest(BaseModel):
    contract_id: int
    customer_name: str
    title: str
    callback_url: str


class PaymentRequest(BaseModel):
    contract_id: int
    amount: float
    currency: str
    callback_url: str


async def _deliver(url: str, payload: dict) -> None:
    await asyncio.sleep(CALLBACK_DELAY_SECONDS)
    with suppress(Exception):
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.post(url, json=payload)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "mock-providers"}


@app.post("/esign/send")
async def esign_send(body: EsignRequest, background: BackgroundTasks) -> dict:
    envelope_id = f"env_{uuid.uuid4().hex[:16]}"
    event_id = f"esign_evt_{uuid.uuid4().hex[:16]}"
    background.add_task(
        _deliver,
        body.callback_url,
        {
            "contract_id": body.contract_id,
            "signature_status": "SIGNED",
            "provider_event_id": event_id,
        },
    )
    return {
        "envelope_id": envelope_id,
        "signing_url": f"https://esign.sandbox.local/sign/{envelope_id}",
        "event_id": event_id,
    }


@app.post("/payment/charge")
async def payment_charge(body: PaymentRequest, background: BackgroundTasks) -> dict:
    intent_id = f"pi_{uuid.uuid4().hex[:16]}"
    event_id = f"pay_evt_{uuid.uuid4().hex[:16]}"
    background.add_task(
        _deliver,
        body.callback_url,
        {
            "contract_id": body.contract_id,
            "payment_status": "PAID",
            "amount": body.amount,
            "currency": body.currency,
            "provider_event_id": event_id,
        },
    )
    return {
        "intent_id": intent_id,
        "payment_url": f"https://pay.sandbox.local/pay/{intent_id}",
        "event_id": event_id,
    }

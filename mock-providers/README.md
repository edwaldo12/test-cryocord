# Mock Provider Sandboxes

A standalone service that stands in for a real e-signature provider (DocuSign-style)
and a real payment gateway (Stripe-style) **over HTTP**. The CRM calls it with a
callback URL; it replies with an envelope/intent and then POSTs a signed/paid
webhook back to the CRM — exercising the real webhook path end to end.

This is the "real sandbox" used by `docker compose`. For tests and offline local
runs the CRM uses an equivalent in-process mock (deterministic, synchronous).

## Run

```bash
cd mock-providers
uv run uvicorn app.main:app --port 9100
```

## Endpoints

| Method | Path | Body | Behaviour |
|---|---|---|---|
| GET | `/health` | — | liveness |
| POST | `/esign/send` | `{contract_id, customer_name, title, callback_url}` | returns `{envelope_id, signing_url, event_id}`, then POSTs `SIGNED` to `callback_url` |
| POST | `/payment/charge` | `{contract_id, amount, currency, callback_url}` | returns `{intent_id, payment_url, event_id}`, then POSTs `PAID` to `callback_url` |

`CALLBACK_DELAY_SECONDS` (default `0.5`) controls how long before the webhook fires.

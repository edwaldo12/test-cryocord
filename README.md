# CRM → ERPNext Integration

A custom CRM service that integrates with **ERPNext** as its accounting backend.
It implements the full pipeline the assessment asks for:

```
Lead → Contract → E-signature → ERPNext Sales Invoice → Payment
```

The CRM owns leads, contracts and the sales pipeline. ERPNext owns invoices and
accounting. The interesting part is the seam between them: signing a contract
must create exactly one ERPNext Sales Invoice, store its id back on the contract,
and stay correct when ERPNext is slow, down, returns an error, or when the same
event is delivered twice.

| | |
|---|---|
| **Backend** | Python 3.11 · FastAPI · SQLAlchemy 2.0 · APScheduler (managed with `uv`) |
| **Frontend** | Next.js 14 (App Router, TypeScript) |
| **Database** | PostgreSQL (Docker) · SQLite (local/tests) |
| **ERPNext** | Real REST adapter + Docker overlay · env-toggled in-memory mock |
| **Tests** | 51 backend tests · `pytest` · 92% coverage · Playwright UI e2e |
| **API docs** | Swagger UI at `/docs` · OpenAPI at [`docs/openapi.json`](docs/openapi.json) · [Postman collection](docs/postman_collection.json) |

**Documentation**
- [Architecture & design decisions](docs/architecture.md) (Layer 1)
- [Integration design + sequence diagrams](docs/integration-design.md) (Layer 2)
- [State ownership](docs/state-ownership.md)

**UI** (Next.js frontend, verified end-to-end with Playwright)

| Dashboard | Contract detail |
|---|---|
| ![Dashboard](docs/screenshots/dashboard.png) | ![Contract detail](docs/screenshots/contract-detail.png) |

**Real ERPNext** — the Sales Invoice the CRM created, shown in ERPNext's own desk
(`ACC-SINV-2026-00001`, customer *Real ERPNext Co*, item *CRM Service: Service
Package A*, RM 50,000.00, submitted):

![ERPNext Sales Invoice](docs/screenshots/erpnext-invoice.png)

---

## 1. Quick start (Docker — everything in containers)

```bash
cp .env.example .env
docker compose up --build
```

- Frontend: <http://localhost:3000>
- API + Swagger UI: <http://localhost:8000/docs>

This starts **five** services: Postgres, the FastAPI API, a **dedicated worker**
(outbox + reconciliation), a standalone **Mock Providers server** (e-signature +
payment sandboxes), and the Next.js frontend. ERPNext defaults to the in-memory
**mock**, so the stack is fully functional immediately — create a lead, a
contract, sign it, and watch the (mock) ERPNext invoice id appear.

To run against a **real ERPNext**, see [§4](#4-erpnext-setup).

## 2. Run locally without Docker

**Backend** (Python 3.11+, [`uv`](https://docs.astral.sh/uv/)):

```bash
cd backend
uv sync
cp .env.example .env                 # defaults: SQLite + mock ERPNext + in-process worker
uv run uvicorn app.api.main:app --reload
# Swagger UI -> http://localhost:8000/docs
```

**Frontend** (Node 20+):

```bash
cd frontend
npm install
echo "NEXT_PUBLIC_API_BASE_URL=http://localhost:8000" > .env.local
npm run dev                          # http://localhost:3000
```

When run locally the API runs the outbox/reconcile worker **in-process**
(`RUN_WORKER_IN_PROCESS=true`), so no separate worker is needed.

## 3. Run the tests

```bash
cd backend
uv run pytest                        # 51 tests, with coverage report
uv run ruff check app tests          # lint
```

Tests run against SQLite + the mock ERPNext (the real adapter is covered with
`respx`-mocked HTTP), so they need no external services.

**Frontend e2e (Playwright)** — drives the whole pipeline through the UI. With the
stack running (`docker compose up`, or the local servers):

```bash
cd frontend
npm run e2e:install     # one-time: download the chromium browser
npm run e2e             # runs e2e/pipeline.spec.ts against http://localhost:3000
```

---

## 4. ERPNext setup

The integration targets a **real ERPNext** via its Frappe REST API — and it has
been **verified live**: signing a contract created genuine, *submitted* Sales
Invoices in a dockerized ERPNext v15 (`ACC-SINV-2026-00001/00002/00003`, company
`My Company`, currency MYR, with the contract's idempotency key stamped on
`po_no`). Three ways to provide an instance, in order of convenience:

### Option A — Docker overlay (included, verified)

```bash
# 1. bring up ERPNext + the CRM stack (first boot: a few minutes to provision)
docker compose -f docker-compose.yml -f docker-compose.erpnext.yml up -d

# 2. provision ERPNext and switch the CRM to real mode — one command
./scripts/erpnext-setup.sh
```

`erpnext-setup.sh` waits for ERPNext, runs the **setup wizard** (creates Company
`My Company` + MYR), **mints an API key/secret** for Administrator via `bench`,
writes them to `.env` (gitignored), and recreates `backend` + `worker` with
`ERPNEXT_MODE=real`. Then:

```bash
curl -s localhost:8000/health          # -> {"erpnext_mode":"real","erpnext_reachable":true}
./scripts/demo.sh                      # run a contract -> real ERPNext Sales Invoice
```

Prefer to do it by hand? Open <http://localhost:8080> (**Administrator / admin**),
complete the setup wizard, then **My Settings → API Access → Generate Keys**, and
put the values in `.env`:

```dotenv
ERPNEXT_MODE=real
ERPNEXT_URL=http://erpnext:8080
ERPNEXT_API_KEY=xxxxxxxxxxxxxxx
ERPNEXT_API_SECRET=yyyyyyyyyyyyyyy
ERPNEXT_COMPANY=My Company
```
…then `docker compose -f docker-compose.yml -f docker-compose.erpnext.yml up -d --no-deps backend worker`.

> ERPNext serves the site `frontend`; the adapter authenticates with
> `Authorization: token <key>:<secret>`, find-or-creates the Customer + a service
> Item, creates the **Sales Invoice**, and submits it via `PUT …/{name}
> {"docstatus":1}` (verified against ERPNext v15).

### Option B — ERPNext Cloud trial

Sign up at <https://frappecloud.com> for a free trial, generate API keys as
above, and set `ERPNEXT_MODE=real` with `ERPNEXT_URL=https://yoursite.frappe.cloud`.

### Option C — Mock (default)

`ERPNEXT_MODE=mock` uses an in-memory ERPNext that behaves like the real one
(idempotent invoice creation keyed by reference, payable invoices). It exists so
the stack is always runnable and the full pipeline is testable offline. It is a
**fallback**, not the integration — the real adapter is the real integration and
its logic is verified by `tests/integration/test_real_adapter.py`.

> **What the CRM does in ERPNext:** find-or-create the **Customer**, find-or-create
> a service **Item**, create a **Sales Invoice** (stamping the contract's
> idempotency reference into `po_no`), optionally **submit** it, and read the
> invoice name/status back. Invoice creation searches by `po_no` first, so a
> retry after a lost response reuses the existing invoice instead of duplicating.

---

## 5. Environment variables

Full reference with defaults in [`backend/.env.example`](backend/.env.example)
(local) and [`.env.example`](.env.example) (Docker). Key ones:

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./crm.db` | CRM database. Docker uses Postgres. |
| `ERPNEXT_MODE` | `mock` | `mock` or `real`. |
| `ERPNEXT_URL` | `http://localhost:8080` | ERPNext base URL (real mode). |
| `ERPNEXT_API_KEY` / `ERPNEXT_API_SECRET` | — | Token auth (secrets; never logged). |
| `ERPNEXT_COMPANY` | `My Company` | Company on the Sales Invoice. |
| `ERPNEXT_SUBMIT_INVOICE` | `true` | Submit the invoice (docstatus 1) after creation. |
| `RUN_WORKER_IN_PROCESS` | `true` | Run the worker inside the API (off in Docker — dedicated worker). |
| `OUTBOX_MAX_ATTEMPTS` | `5` | Retries before an invoice job is marked FAILED. |
| `OUTBOX_BACKOFF_*` | `5 / 3 / 600` | Exponential backoff base/factor/max (seconds). |
| `RECONCILE_INTERVAL_SECONDS` | `300` | Reconciliation cadence. |
| `ESIGN_AUTO_SIGN` / `PAYMENT_AUTO_CAPTURE` | `true` | Mock providers fire their webhook back automatically. |

Secrets are typed as Pydantic `SecretStr` and only ever read via
`.get_secret_value()` inside the ERPNext adapter — they are never serialized or
logged.

---

## 6. API + example requests

Interactive docs: **<http://localhost:8000/docs>**. End-to-end with `curl`:

```bash
# 1. Create a lead
curl -s localhost:8000/leads -H 'Content-Type: application/json' -d '{
  "name":"John Tan","email":"john@example.com","phone":"+60123456789",
  "source":"website","assigned_to":"salesperson_1"}'
# -> {"id":1,"stage":"NEW",...}

# 2. Move it along the pipeline
curl -s -X PATCH localhost:8000/leads/1/stage \
  -H 'Content-Type: application/json' -d '{"stage":"NEGOTIATION"}'

# 3. Create a contract (creates the Customer, links the Lead)
curl -s localhost:8000/contracts -H 'Content-Type: application/json' -d '{
  "lead_id":1,"customer_name":"John Tan",
  "contract_title":"Service Package A","amount":50000,"currency":"MYR"}'
# -> {"id":1,"status":"DRAFT","invoice_status":"NONE",...}

# 4a. Sign manually ...
curl -s -X POST localhost:8000/contracts/1/sign
# ... or 4b. via the e-signature webhook (idempotent on provider_event_id)
curl -s localhost:8000/webhooks/esignature -H 'Content-Type: application/json' -d '{
  "contract_id":1,"signature_status":"SIGNED","provider_event_id":"esign_event_001"}'

# 5. The worker creates the ERPNext invoice. (Local/in-process: a few seconds.
#    To force it now:)
curl -s -X POST localhost:8000/admin/process-outbox        # {"processed":1}

# 6. Read contract status — note erpnext_invoice_id stored back
curl -s localhost:8000/contracts/1
# -> {"id":1,"status":"INVOICED","invoice_status":"CREATED",
#     "erpnext_invoice_id":"ACC-SINV-2026-00001","payment_status":"UNPAID",...}

# 7. Payment webhook (idempotent; never creates another invoice)
curl -s localhost:8000/webhooks/payment -H 'Content-Type: application/json' -d '{
  "contract_id":1,"payment_status":"PAID","amount":50000,"currency":"MYR",
  "provider_event_id":"payment_event_001"}'
# -> {"status":"PAID","payment_status":"PAID",...}
```

**Mock provider sandboxes** (the two "optional extra" items, built as services):

```bash
curl -s -X POST localhost:8000/contracts/1/send-for-signature   # mock DocuSign-style
curl -s -X POST localhost:8000/contracts/1/create-payment       # mock Stripe-style
```

**Recovery / ops endpoints:**

```bash
curl -s -X POST localhost:8000/contracts/1/retry-invoice        # re-arm a FAILED invoice
curl -s -X POST localhost:8000/admin/reconcile                  # reconcile CRM vs ERPNext
```

---

## 7. Failure handling

Five mechanisms work together (the assessment asks for at least one):

1. **Idempotency / dedup ledger** — webhooks are deduplicated by
   `provider_event_id`; invoice creation is guarded by a per-contract idempotency
   key and an "already has invoice id" check. Duplicate signed / e-sign / payment
   events are no-ops.
2. **Transactional outbox** — signing and the "create invoice" job are committed
   in the *same* transaction, so the side effect is never lost and never fires early.
3. **Dedicated worker + exponential backoff** — a separate process drains the
   outbox; *ERPNext unavailable* / *5xx* are retried with backoff up to a cap.
4. **Failed status + retry endpoint** — after the retries are exhausted the job is
   `FAILED` and `POST /contracts/{id}/retry-invoice` re-arms it. Permanent (4xx)
   errors fail fast without pointless retries.
5. **Reconciliation** — `POST /admin/reconcile` (and a scheduled job) recovers an
   invoice ERPNext created but whose response was lost (searching by reference),
   re-queues stuck jobs, and syncs payments settled in ERPNext.

Plus: Pydantic rejects missing/invalid fields with `422`; domain errors map to a
consistent `{"error": {...}}` envelope; secrets come only from the environment.

See [docs/integration-design.md](docs/integration-design.md) for the failure
matrix and sequence diagrams.

---

## 8. Project structure

```
backend/app/
  domain/          pure business logic — entities, enums, state machines, outbox, errors
  application/     use cases + ports (interfaces): ERPNext, repositories, UoW, clock, providers
  infrastructure/  adapters — SQLAlchemy repos/UoW, ERPNext real+mock, mock providers, worker, config
  api/             FastAPI routers, Pydantic schemas, DI container, error handlers
backend/tests/     unit (domain) + integration (API, worker, reconcile, real adapter)
frontend/          Next.js app — dashboard, leads, contracts, contract detail
mock-providers/    standalone e-signature + payment sandbox server (real HTTP webhooks)
docs/              architecture, integration design, state ownership, OpenAPI, Postman
docker-compose.yml + docker-compose.erpnext.yml
```

The dependency rule points inward: `domain` imports nothing; `application` depends
only on `domain` + ports; `infrastructure` and `api` implement the ports. This is
what makes the ERPNext integration swappable and the core logic fast to test.

---

## 9. Assumptions, limitations, trade-offs

- **Custom CRM, ERPNext as accounting backend.** Cleanest separation of concerns
  and the best showcase of layered architecture. Rationale + alternatives in
  [docs/architecture.md](docs/architecture.md).
- **Contract ids are integers.** The PDF's `"contract_123"` examples are
  illustrative; the API uses integer surrogate keys. Webhooks reference the numeric id.
- **Two mock-provider modes.** A standalone **Mock Providers server**
  (`mock-providers/`) simulates the e-signature and payment sandboxes over real
  HTTP: the CRM calls it and it POSTs the signed/paid webhook back across the
  network (this is what `docker compose` uses). For tests and offline local runs
  the CRM uses an equivalent **in-process** mock that fires the webhook
  synchronously (deterministic). Both are selected by config
  (`ESIGN_PROVIDER_URL` / `PAYMENT_GATEWAY_URL` set ⇒ HTTP server; empty ⇒
  in-process). No real DocuSign/Stripe is contacted — faithful mocks by design.
- **ERPNext API keys are generated manually** (one UI step) — there is no reliable
  way to mint and inject them fully unattended. Documented in §4.
- **Single worker assumed.** The outbox claim is a simple status update; running
  multiple workers would want `SELECT ... FOR UPDATE SKIP LOCKED` (trivial to add
  on Postgres). The dedicated worker container is already horizontally separable.
- **No auth on the CRM API.** Out of scope for the prototype; would be the first
  production addition.
- **`create_all()` instead of migrations** — fine for a prototype; Alembic in production.

## 10. What I would add with more time

- Alembic migrations and `SELECT ... FOR UPDATE SKIP LOCKED` for multi-worker outbox.
- AuthN/AuthZ (API keys / OAuth) and per-salesperson scoping.
- Webhook signature verification (HMAC) on the provider callbacks.
- Push the ERPNext invoice **Item** per contract and richer line items / taxes.
- Observability: structured logs, metrics on outbox lag and reconciliation drift.
- A real payment/e-signature sandbox behind the existing ports (no core changes).

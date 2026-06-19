# Integration Design (Layer 2)

How the CRM and ERPNext stay consistent across the seam:

```
Contract signed → ERPNext Sales Invoice created → invoice id stored in CRM → payment tracked
```

## Trigger, payload, endpoint, auth

**What triggers invoice creation.** The contract transitioning `DRAFT → SIGNED`
(via `POST /contracts/{id}/sign` or a `SIGNED` e-signature webhook). In the *same
DB transaction* as that transition, a `CREATE_INVOICE` row is written to the
**outbox**. Nothing calls ERPNext synchronously on the request path.

**What carries it out.** A dedicated worker drains the outbox and calls the
`ERPNextPort`. Creating one Sales Invoice involves:

| Step | ERPNext mechanism |
|---|---|
| Idempotency check | `GET /api/resource/Sales Invoice?filters=[["po_no","=","<ref>"]]` |
| Ensure customer | `GET /api/resource/Customer/<name>` → else `POST /api/resource/Customer` |
| Ensure item | `GET /api/resource/Item/<code>` → else `POST /api/resource/Item` |
| Create invoice | `POST /api/resource/Sales Invoice` |
| Submit (optional) | `PUT /api/resource/Sales Invoice/<name>` `{"docstatus":1}` |
| Read back | `GET /api/resource/Sales Invoice/<name>` |

**Payload sent to ERPNext** (create):

```json
{
  "customer": "John Tan",
  "currency": "MYR",
  "po_no": "9f1c…",                  // contract idempotency_key — the dedup anchor
  "company": "My Company",
  "items": [
    { "item_code": "CRM Service", "item_name": "Service Package A",
      "description": "Service Package A", "qty": 1, "rate": 50000 }
  ]
}
```

**Authentication.** Frappe token auth — `Authorization: token <api_key>:<api_secret>`
on every request. The key/secret are `SecretStr`, sourced only from the
environment, read solely inside the adapter, and never logged or serialized.

**Storing the reference.** On success the worker calls
`Contract.mark_invoice_created(invoice_id)`, which sets `erpnext_invoice_id`,
`invoice_status = CREATED`, and advances `status → INVOICED`. The CRM keeps only
the **reference** plus a simplified mirror of status.

**Tracking creation status.** `invoice_status`:
`NONE → PENDING (queued) → CREATED | FAILED`, plus the outbox row's own
`PENDING/PROCESSING/DONE/FAILED` and `attempts`.

## Happy path

```mermaid
sequenceDiagram
    autonumber
    participant U as Client
    participant API as CRM API
    participant DB as CRM DB
    participant W as Worker
    participant ERP as ERPNext

    U->>API: POST /contracts/{id}/sign
    API->>DB: BEGIN; contract DRAFT→SIGNED; invoice_status=PENDING;<br/>INSERT outbox(CREATE_INVOICE); COMMIT
    API-->>U: 200 {status:SIGNED, invoice_status:PENDING}

    W->>DB: claim due job → PROCESSING (commit)
    W->>ERP: find by po_no → none
    W->>ERP: ensure Customer, ensure Item
    W->>ERP: POST Sales Invoice (po_no=ref)
    ERP-->>W: {name: ACC-SINV-2026-00001}
    W->>DB: erpnext_invoice_id set; invoice_status=CREATED;<br/>status=INVOICED; lead=INVOICED; job=DONE (commit)

    U->>API: POST /webhooks/payment {provider_event_id}
    API->>DB: dedup; payment_status=PAID; status=PAID; lead=PAID
    API-->>U: 200 {payment_status:PAID}
```

## Failure matrix

| Scenario | Behaviour |
|---|---|
| **ERPNext is down** (connect/timeout) | Adapter raises `ERPNextUnavailableError` (retriable). Worker schedules a retry with exponential backoff. The API response was never blocked on this. |
| **ERPNext returns 5xx** | Treated as retriable → backoff retry. |
| **ERPNext returns 4xx** (bad data) | `ERPNextResponseError(retriable=False)` → job `FAILED` immediately, `invoice_status=FAILED`. No pointless retries. |
| **Same signed event delivered twice** | `Contract.sign()` only transitions from `DRAFT`; the second call is a no-op and enqueues no second job. E-sign webhooks also dedup on `provider_event_id`. |
| **Duplicate e-signature / payment webhook** | `processed_events` ledger (`provider`,`event_id`) makes the handler a no-op on repeat. |
| **ERPNext created the invoice but the CRM lost the response** | Next attempt's `find_invoice_by_reference(po_no)` returns the existing invoice → reused, not duplicated. Reconciliation does the same for jobs that never came back. |
| **Invoice already created** | `can_create_invoice()` is false (id present) → the worker marks the job `DONE` without calling ERPNext; `begin_invoice()` refuses to re-open a `CREATED` invoice. |
| **Missing/invalid fields** | Pydantic → `422` with field errors, before any domain logic. |
| **Payment arrives before invoicing** | `payment_status=PAID` recorded, but `status` stays until `INVOICED` (mark_paid only advances from `INVOICED`). |

## Retries & failed events

```mermaid
flowchart TD
    P[PENDING job, due] --> C[claim → PROCESSING]
    C --> X{call ERPNext}
    X -->|success| D[store invoice id<br/>job DONE]
    X -->|retriable & attempts<max| R[attempts++<br/>next_retry_at = now + base·factorᵃᵗᵗ<br/>back to PENDING]
    X -->|permanent OR attempts=max| F[job FAILED<br/>invoice_status=FAILED]
    R --> P
    F --> M["POST /contracts/{id}/retry-invoice<br/>or scheduled reconcile → re-arm"]
    M --> P
```

- **Backoff:** `min(max, base · factorᵃᵗᵗᵉᵐᵖᵗˢ)`, defaults `base=5s, factor=3, max=600s`.
- **Claim/work/persist split:** ERPNext is called with no DB transaction held, so a
  slow ERPNext never blocks the database.
- **Manual recovery:** `POST /contracts/{id}/retry-invoice` re-arms a `FAILED`
  job (idempotent; ERPNext's `po_no` search prevents duplicates).

## Webhooks update the CRM

- **E-signature** (`POST /webhooks/esignature`): dedup on `provider_event_id`; a
  `SIGNED` status runs the same `complete_signing` path as manual signing
  (transition once, enqueue one invoice job); `DECLINED` records the status only.
- **Payment** (`POST /webhooks/payment`): dedup on `provider_event_id`; sets
  `payment_status=PAID`, advances `status`/lead to `PAID` when already invoiced,
  and **never** creates an invoice.

## Reconciliation

`POST /admin/reconcile` (and a scheduled job every `RECONCILE_INTERVAL_SECONDS`)
scans contracts in `SIGNED`/`INVOICED` and:

```mermaid
flowchart TD
    S[for each reconcilable contract] --> A{signed, no invoice id?}
    A -->|yes| B[find invoice by reference in ERPNext]
    B -->|found| C[store id → recovered]
    B -->|not found, job FAILED| Q[re-queue invoice job]
    A -->|no| D{has invoice id, unpaid?}
    D -->|yes| E[read ERPNext invoice status]
    E -->|paid / outstanding=0| G[mark CRM paid → synced]
```

This is the safety net that closes the "ERPNext did it but we didn't hear back"
gap and keeps the CRM's payment mirror eventually consistent with ERPNext's truth.

## State ownership at a glance

| State | Owner |
|---|---|
| Lead stage, contract lifecycle, salesperson | CRM |
| Invoice document, invoice number, accounting | ERPNext |
| Payment confirmation / outstanding | ERPNext / payment provider |
| Simplified status shown to sales/customer | CRM mirror |

Full discussion in [state-ownership.md](state-ownership.md).

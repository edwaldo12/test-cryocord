# Architecture & Design Decisions (Layer 1)

## Approach: custom CRM, ERPNext as the accounting backend

Three options were on the table:

| Approach | Verdict |
|---|---|
| **Build the CRM inside ERPNext/Frappe** (DocTypes, hooks) | Fast to get invoices, but couples the CRM to Frappe, makes the "clean layered architecture" hard to show, and is heavier for a reviewer to run. |
| **Custom CRM service, ERPNext as ERP/accounting backend** ✅ | Clean separation of concerns, a swappable ERPNext boundary, and a codebase that demonstrates layering and testing. Chosen. |
| **Hybrid** | More moving parts than the problem needs. |

I chose the **custom CRM** because the assessment is explicitly about *the seam*
between a CRM and ERPNext — "design CRM functionality, understand ERPNext, build a
working integration, handle real-world integration problems." A standalone service
with ERPNext behind a port lets that seam be modelled explicitly, tested in
isolation, and swapped between a real and a mock ERPNext.

### ERPNext CRM vs custom CRM — trade-offs

**ERPNext/Frappe CRM — pros:** invoices, customers and accounting already exist;
no integration to build; mature permissions. **Cons:** business logic lives in
Frappe DocTypes and Python hooks, which is hard to unit-test in isolation; you
inherit Frappe's data model and upgrade cycle; demonstrating clean architecture
is awkward.

**Custom CRM — pros:** full control of the domain model and pipeline rules; a
clean hexagonal design; fast, dependency-free tests; the ERPNext integration is
an explicit, observable boundary where all the interesting failure handling
lives. **Cons:** you must build and own the integration and reconciliation
(which is exactly the point of this exercise).

## What each system owns

| Concern | Owner |
|---|---|
| Lead, sales pipeline stage, salesperson assignment | **CRM** |
| Contract lifecycle and signature status | **CRM** |
| Customer/Contact record (CRM mirror) | **CRM** |
| Sales Invoice document, invoice number, accounting entries | **ERPNext** |
| Actual payment confirmation / outstanding amount | **ERPNext / payment provider** |
| Invoice *reference* + a simplified status for sales users | **CRM (mirror)** |

The CRM never re-implements accounting. It stores a **reference** to the ERPNext
invoice and a **simplified mirror** of invoice/payment status for sales users. The
source of truth for money is ERPNext; reconciliation pulls ERPNext's truth back
into the CRM mirror. Full table in [state-ownership.md](state-ownership.md).

## Hexagonal (ports & adapters) layering

```mermaid
flowchart TD
    subgraph API["api — FastAPI"]
        R[routers + schemas]
        DI[DI container]
        EH[error handlers]
    end
    subgraph APP["application — use cases"]
        UC[CreateLead, CreateContract, SignContract,\nProcessInvoiceOutbox, Reconcile, webhooks...]
        P[ports: ERPNextPort, Repositories,\nUnitOfWork, Clock, Providers]
    end
    subgraph DOM["domain — pure"]
        E[entities: Lead, Customer, Contract, OutboxEvent]
        SM[state machines + enums + errors]
    end
    subgraph INFRA["infrastructure — adapters"]
        DB[SQLAlchemy repos + UoW]
        ERP[ERPNext Real / Mock adapter]
        PROV[Mock e-sign + payment providers]
        WK[outbox worker + scheduler]
    end

    R --> UC
    DI --> UC
    UC --> P
    UC --> E
    E --> SM
    DB -.implements.-> P
    ERP -.implements.-> P
    PROV -.implements.-> P
    WK --> UC
```

**Dependency rule:** `domain` imports nothing external; `application` depends only
on `domain` and the port interfaces; `infrastructure` and `api` implement those
ports. Result: the domain and use cases are framework-free and unit-tested without
a database or HTTP, and the ERPNext integration is a single swappable adapter.

## CRM data model

```mermaid
erDiagram
    LEAD ||--o{ CONTRACT : "converts to"
    CUSTOMER ||--o{ CONTRACT : "billed to"
    CONTRACT ||--o| OUTBOX_EVENT : "create-invoice job"

    LEAD {
      int id
      string name
      string email
      string phone
      string source
      string assigned_to
      enum stage
    }
    CUSTOMER {
      int id
      string name
      string email
    }
    CONTRACT {
      int id
      int lead_id
      int customer_id
      string title
      decimal amount
      string currency
      enum status
      enum signature_status
      enum invoice_status
      enum payment_status
      string erpnext_invoice_id
      string idempotency_key
    }
    OUTBOX_EVENT {
      int id
      string type
      int contract_id
      enum status
      int attempts
      datetime next_retry_at
    }
    PROCESSED_EVENT {
      string provider
      string event_id
    }
```

Every "minimum CRM concept" from the brief is present:

| Concept | Where |
|---|---|
| Lead | `Lead` |
| Customer / Contact | `Customer` (find-or-created from `customer_name`) |
| Sales pipeline stage | `Lead.stage` (state machine) |
| Contract | `Contract` |
| Contract signature status | `Contract.signature_status` |
| ERPNext invoice reference | `Contract.erpnext_invoice_id` |
| Invoice status | `Contract.invoice_status` |
| Payment status | `Contract.payment_status` |
| Assigned salesperson / owner | `Lead.assigned_to` |

## ERPNext data-model touchpoints

The adapter touches three ERPNext doctypes over the REST API:

- **Customer** — find-or-create by name.
- **Item** — find-or-create one service item (`ERPNEXT_DEFAULT_ITEM`).
- **Sales Invoice** — created with the customer, currency, a single line item
  (the contract title at the contract amount), and the contract's idempotency
  reference in `po_no`; optionally submitted.

Detail and payloads in [integration-design.md](integration-design.md).

## Lead → contract → invoice flow

```mermaid
flowchart LR
    A[POST /leads] --> B[PATCH /leads/:id/stage]
    B --> C[POST /contracts\nCustomer find-or-create\nlead → CONTRACT_CREATED]
    C --> D{sign}
    D -->|"POST /contracts/:id/sign"| E
    D -->|"POST /webhooks/esignature"| E[contract SIGNED\n+ outbox job\nin one transaction]
    E --> F[worker: create ERPNext\nSales Invoice]
    F --> G[store erpnext_invoice_id\ncontract → INVOICED\nlead → INVOICED]
    G --> H[POST /webhooks/payment\ncontract → PAID, lead → PAID]
```

## How e-signature fits

Both options from the brief are implemented. **Manual** (`POST
/contracts/:id/sign`) and **webhook** (`POST /webhooks/esignature`) converge on
the same domain operation: `Contract.sign()` transitions `DRAFT → SIGNED`
*once* and enqueues exactly one invoice job. A mock e-signature *provider*
(`POST /contracts/:id/send-for-signature`) simulates a DocuSign-style sandbox.
Behind the `EsignProvider` port there are two interchangeable implementations: a
**standalone Mock Providers server** (`mock-providers/`) that the CRM calls over
HTTP and that POSTs the signed webhook back across the network (used by Docker),
and an **in-process** mock that fires the callback synchronously (tests/offline).
A real DocuSign integration would be a third implementation of the same port.

## How the payment gateway fits

A payment is a **separate, later** event that updates payment state and never
touches invoicing. `POST /webhooks/payment` is idempotent on `provider_event_id`.
A mock payment *gateway* (`POST /contracts/:id/create-payment`) simulates a
Stripe-style sandbox behind the `PaymentGateway` port — the same standalone HTTP
server (real webhook callback) or in-process mock as the e-sign side. If a paid
webhook arrives *before* the invoice exists, the payment is recorded and the
contract is promoted to `PAID` when the invoice is later created, so event
ordering can never strand the contract.

## Failure-handling strategy (summary)

Transactional **outbox** + dedicated **worker** + **retries with backoff** +
**FAILED status with a retry endpoint** + **reconciliation**, all made safe by
**idempotency keys** and a **processed-event ledger**. The full matrix
("what if ERPNext is down / errors / double-delivers / loses the response") is in
[integration-design.md](integration-design.md).

## What I'd build first vs defer (in a real project)

**First:** the core pipeline and the outbox + idempotent ERPNext invoice creation
— that is the irreducible value and the riskiest seam. Then the failure handling
(retry/reconcile), because integration bugs are expensive in production.

**Defer:** auth/permissions, migrations (Alembic), multi-worker locking, webhook
signature verification, richer invoice line items/taxes, and a real
payment/e-signature sandbox (drops behind the existing ports with no core change).
The mock ERPNext/providers let the whole flow be demonstrated and tested while
those are deferred.

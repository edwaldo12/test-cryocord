# State Ownership

A recurring source of integration bugs is two systems each believing they own the
same fact. The rule here: **each fact has exactly one owner**; everyone else holds
a *reference* or a *mirror* and reconciles to the owner.

| State | Owner | Where it lives | Notes |
|---|---|---|---|
| Lead pipeline stage | **CRM** | `Lead.stage` | Manual stages (NEW…NEGOTIATION) + system stages driven by contract events. |
| Salesperson / owner | **CRM** | `Lead.assigned_to` | |
| Contract lifecycle | **CRM** | `Contract.status` | `DRAFT → SIGNED → INVOICED → PAID`. |
| Signature status | **CRM** | `Contract.signature_status` | Mirror of the e-sign provider's outcome. |
| Customer/Contact | **CRM** (mirror) | `Customer` | Also created in ERPNext as a Customer doctype during invoicing. |
| **Invoice document** | **ERPNext** | ERPNext `Sales Invoice` | Number, line items, taxes, ledger entries. |
| **Invoice reference** | CRM (reference) | `Contract.erpnext_invoice_id` | The CRM stores the id only, not the document. |
| Invoice creation status | **CRM** (process state) | `Contract.invoice_status` + outbox row | Tracks *the CRM's attempt*, not ERPNext's accounting. |
| **Payment confirmation / outstanding** | **ERPNext / payment provider** | ERPNext invoice status, Payment Entry | Source of truth for money. |
| Payment status (simplified) | **CRM** (mirror) | `Contract.payment_status` | `UNPAID/PAID` mirror for sales users; reconciled from ERPNext. |
| Display status for sales/customer | **CRM** | derived from the above | The simplified view a salesperson sees. |

## Why this split

- **ERPNext owns money.** Invoice numbers, accounting entries and payment
  settlement are ERPNext's responsibility. The CRM must never invent or mutate
  them — it would create two conflicting ledgers.
- **The CRM owns the sales process.** Pipeline stages, who owns a lead, and the
  contract lifecycle are CRM concepts ERPNext has no opinion about.
- **References and mirrors flow one way.** The CRM stores ERPNext's invoice id
  (a reference) and a *simplified mirror* of invoice/payment status so sales users
  get a fast, friendly view. The mirror is updated by webhooks and corrected by
  reconciliation; when CRM and ERPNext disagree, **ERPNext wins**.

## Consistency model

The CRM mirror is **eventually consistent** with ERPNext:

- **Forward path:** signing enqueues invoice creation (transactional outbox); the
  worker writes ERPNext's invoice id back into the CRM reference.
- **Correction path:** reconciliation reads ERPNext and repairs the CRM mirror —
  recovering a lost invoice response and syncing settled payments.

This keeps the two systems honest without the CRM ever pretending to own ERPNext's
accounting truth.

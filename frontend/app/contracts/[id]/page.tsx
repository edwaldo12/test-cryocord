"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import {
  ContractStatusPill,
  InvoicePill,
  PaymentPill,
  SignaturePill,
  money,
  shortDate,
} from "@/components/ui";
import { useToast } from "@/components/useToast";
import type { Contract } from "@/lib/types";

export default function ContractDetailPage() {
  const params = useParams<{ id: string }>();
  const id = Number(params.id);
  const [contract, setContract] = useState<Contract | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const { show, node } = useToast();

  const load = useCallback(async () => {
    try {
      setError(null);
      setContract(await api.getContract(id));
    } catch (e) {
      setContract(null); // drop any stale data so we don't show a phantom contract
      setError((e as Error).message);
    }
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  const act = async (fn: () => Promise<string>) => {
    setBusy(true);
    try {
      show(await fn());
      await load();
    } catch (e) {
      show((e as Error).message, true);
    } finally {
      setBusy(false);
    }
  };

  if (error) {
    return (
      <div className="empty">
        {error} · <Link href="/contracts">Back to contracts</Link>
      </div>
    );
  }

  if (!contract) {
    return <div className="empty">Loading contract…</div>;
  }

  const c = contract;
  const canSign = c.status === "DRAFT";
  const canProcess = c.invoice_status === "PENDING";
  const canRetry = c.invoice_status === "FAILED";
  const canPay = c.status === "INVOICED" && c.payment_status === "UNPAID";

  return (
    <>
      <div className="page-head">
        <div>
          <p className="muted mono" style={{ margin: 0 }}>CONTRACT #{c.id}</p>
          <h1 className="page-title">{c.title}</h1>
          <p className="page-subtitle">
            <Link href="/contracts">← All contracts</Link> · Lead{" "}
            <Link href="/leads">#{c.lead_id}</Link>
          </p>
        </div>
        <div className="stat amount">{money(c.amount, c.currency)}</div>
      </div>

      <div className="grid grid-2">
        <div className="stack">
          <div className="card">
            <h2 className="section-title">Lifecycle</h2>
            <dl className="dl">
              <dt>Contract status</dt>
              <dd><ContractStatusPill status={c.status} /></dd>
              <dt>Signature</dt>
              <dd><SignaturePill status={c.signature_status} /></dd>
              <dt>Invoice (ERPNext)</dt>
              <dd><InvoicePill status={c.invoice_status} /></dd>
              <dt>Payment</dt>
              <dd><PaymentPill status={c.payment_status} /></dd>
            </dl>
          </div>

          <div className="card">
            <h2 className="section-title">ERPNext & accounting</h2>
            <dl className="dl">
              <dt>ERPNext invoice ID</dt>
              <dd className="mono">{c.erpnext_invoice_id ?? "—"}</dd>
              <dt>Amount</dt>
              <dd className="amount">{money(c.amount, c.currency)}</dd>
              <dt>Paid amount</dt>
              <dd className="amount">{money(c.paid_amount, c.currency)}</dd>
              <dt>Signed at</dt>
              <dd>{shortDate(c.signed_at)}</dd>
              <dt>Paid at</dt>
              <dd>{shortDate(c.paid_at)}</dd>
            </dl>
          </div>
        </div>

        <div className="card" style={{ alignSelf: "start" }}>
          <h2 className="section-title">Actions</h2>
          <div className="stack">
            <div>
              <strong>1 · Sign the contract</strong>
              <p className="muted" style={{ margin: "4px 0 8px" }}>
                Manual signing or the mock e-signature provider. Signing queues the
                ERPNext invoice.
              </p>
              <div className="btn-row">
                <button className="btn btn-primary btn-sm" disabled={!canSign || busy}
                  onClick={() => act(async () => {
                    await api.signContract(c.id);
                    return "Contract signed";
                  })}>
                  Sign manually
                </button>
                <button className="btn btn-sm" disabled={!canSign || busy}
                  onClick={() => act(async () => {
                    const r = await api.sendForSignature(c.id);
                    return `Sent to e-sign provider · ${r.signing_url}`;
                  })}>
                  Send for e-signature
                </button>
              </div>
            </div>

            <div>
              <strong>2 · Create the ERPNext invoice</strong>
              <p className="muted" style={{ margin: "4px 0 8px" }}>
                Drained automatically by the worker; trigger or retry it here.
              </p>
              <div className="btn-row">
                <button className="btn btn-sm" disabled={!canProcess || busy}
                  onClick={() => act(async () => {
                    const r = await api.processOutbox();
                    return `Queue drained · ${r.processed} processed`;
                  })}>
                  Process now
                </button>
                <button className="btn btn-sm btn-danger" disabled={!canRetry || busy}
                  onClick={() => act(async () => {
                    await api.retryInvoice(c.id);
                    return "Invoice job re-armed for retry";
                  })}>
                  Retry failed invoice
                </button>
              </div>
            </div>

            <div>
              <strong>3 · Collect payment</strong>
              <p className="muted" style={{ margin: "4px 0 8px" }}>
                Mock payment gateway issues a payment link and posts the webhook back.
              </p>
              <div className="btn-row">
                <button className="btn btn-primary btn-sm" disabled={!canPay || busy}
                  onClick={() => act(async () => {
                    const r = await api.createPayment(c.id);
                    return `Payment captured · ${r.payment_url}`;
                  })}>
                  Create payment
                </button>
                <button className="btn btn-sm" disabled={busy}
                  onClick={() => act(async () => {
                    const r = await api.reconcile();
                    return `Reconciled · ${r.recovered_invoices} recovered, ${r.payments_synced} synced`;
                  })}>
                  Reconcile
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
      {node}
    </>
  );
}

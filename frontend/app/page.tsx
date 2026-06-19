"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import {
  ContractStatusPill,
  InvoicePill,
  PaymentPill,
  money,
} from "@/components/ui";
import { useToast } from "@/components/useToast";
import type { Contract, Lead, LeadStage } from "@/lib/types";

const STAGES: LeadStage[] = [
  "NEW",
  "CONTACTED",
  "QUALIFIED",
  "NEGOTIATION",
  "CONTRACT_CREATED",
  "SIGNED",
  "INVOICED",
  "PAID",
];

export default function DashboardPage() {
  const [leads, setLeads] = useState<Lead[]>([]);
  const [contracts, setContracts] = useState<Contract[]>([]);
  const [busy, setBusy] = useState(false);
  const { show, node } = useToast();

  const load = useCallback(async () => {
    try {
      const [l, c] = await Promise.all([api.listLeads(), api.listContracts()]);
      setLeads(l);
      setContracts(c);
    } catch (e) {
      show((e as Error).message, true);
    }
  }, [show]);

  useEffect(() => {
    load();
  }, [load]);

  const run = async (fn: () => Promise<string>) => {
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

  const invoiced = contracts.filter((c) => c.invoice_status === "CREATED").length;
  const revenue = contracts
    .filter((c) => c.payment_status === "PAID")
    .reduce((sum, c) => sum + (c.paid_amount ?? c.amount), 0);
  const currency = contracts[0]?.currency ?? "MYR";
  const counts = (stage: LeadStage) => leads.filter((l) => l.stage === stage).length;

  return (
    <>
      <div className="page-head">
        <div>
          <h1 className="page-title">Dashboard</h1>
          <p className="page-subtitle">Pipeline health and CRM → ERPNext operations.</p>
        </div>
        <div className="btn-row">
          <button className="btn btn-sm" disabled={busy} onClick={() =>
            run(async () => {
              const r = await api.processOutbox();
              return `Outbox drained · ${r.processed} job(s) processed`;
            })
          }>
            Process invoice queue
          </button>
          <button className="btn btn-sm" disabled={busy} onClick={() =>
            run(async () => {
              const r = await api.reconcile();
              return `Reconciled · ${r.recovered_invoices} recovered, ${r.payments_synced} payments synced`;
            })
          }>
            Reconcile with ERPNext
          </button>
        </div>
      </div>

      <div className="grid grid-3" style={{ marginBottom: 16 }}>
        <div className="card">
          <div className="stat-label">Total leads</div>
          <div className="stat">{leads.length}</div>
        </div>
        <div className="card">
          <div className="stat-label">Invoices in ERPNext</div>
          <div className="stat">{invoiced}</div>
        </div>
        <div className="card">
          <div className="stat-label">Collected revenue</div>
          <div className="stat">{money(revenue, currency)}</div>
        </div>
      </div>

      <div className="card" style={{ marginBottom: 16 }}>
        <h2 className="section-title">Sales pipeline</h2>
        <div className="pipeline">
          {STAGES.map((stage) => (
            <div className="stage" key={stage}>
              <div className="stage-name">{stage}</div>
              <div className="stage-count">{counts(stage)}</div>
            </div>
          ))}
        </div>
      </div>

      <div className="card card-pad-0">
        <div className="row-between" style={{ padding: "16px 18px" }}>
          <h2 className="section-title" style={{ margin: 0 }}>Recent contracts</h2>
          <Link href="/contracts" className="btn btn-sm">View all</Link>
        </div>
        {contracts.length === 0 ? (
          <div className="empty">No contracts yet. Create a lead, then a contract.</div>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Contract</th>
                <th>Amount</th>
                <th>Status</th>
                <th>Invoice</th>
                <th>ERPNext ID</th>
                <th>Payment</th>
              </tr>
            </thead>
            <tbody>
              {contracts.slice(0, 6).map((c) => (
                <tr key={c.id}>
                  <td>
                    <Link href={`/contracts/${c.id}`}>
                      <strong>{c.title}</strong>
                    </Link>
                    <div className="muted mono">#{c.id}</div>
                  </td>
                  <td className="amount">{money(c.amount, c.currency)}</td>
                  <td><ContractStatusPill status={c.status} /></td>
                  <td><InvoicePill status={c.invoice_status} /></td>
                  <td className="mono">{c.erpnext_invoice_id ?? "—"}</td>
                  <td><PaymentPill status={c.payment_status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      {node}
    </>
  );
}

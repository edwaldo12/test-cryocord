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
import type { Contract, Lead } from "@/lib/types";

const empty = { lead_id: "", customer_name: "", contract_title: "", amount: "", currency: "MYR" };

export default function ContractsPage() {
  const [contracts, setContracts] = useState<Contract[]>([]);
  const [leads, setLeads] = useState<Lead[]>([]);
  const [form, setForm] = useState({ ...empty });
  const [busy, setBusy] = useState(false);
  const { show, node } = useToast();

  const load = useCallback(async () => {
    try {
      const [c, l] = await Promise.all([api.listContracts(), api.listLeads()]);
      setContracts(c);
      setLeads(l);
    } catch (e) {
      show((e as Error).message, true);
    }
  }, [show]);

  useEffect(() => {
    load();
  }, [load]);

  const create = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const contract = await api.createContract({
        lead_id: Number(form.lead_id),
        customer_name: form.customer_name,
        contract_title: form.contract_title,
        amount: Number(form.amount),
        currency: form.currency.toUpperCase(),
      });
      show(`Contract "${contract.title}" created`);
      setForm({ ...empty });
      await load();
    } catch (e) {
      show((e as Error).message, true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <div className="page-head">
        <div>
          <h1 className="page-title">Contracts</h1>
          <p className="page-subtitle">
            Sign contracts to trigger ERPNext invoicing and track payment.
          </p>
        </div>
      </div>

      <div className="grid grid-2">
        <div className="card card-pad-0">
          {contracts.length === 0 ? (
            <div className="empty">No contracts yet. Create one on the right.</div>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>Contract</th>
                  <th>Amount</th>
                  <th>Status</th>
                  <th>Invoice</th>
                  <th>Payment</th>
                </tr>
              </thead>
              <tbody>
                {contracts.map((c) => (
                  <tr
                    key={c.id}
                    className="clickable"
                    onClick={() => (window.location.href = `/contracts/${c.id}`)}
                  >
                    <td>
                      <strong>{c.title}</strong>
                      <div className="muted mono">#{c.id} · {c.erpnext_invoice_id ?? "no invoice"}</div>
                    </td>
                    <td className="amount">{money(c.amount, c.currency)}</td>
                    <td><ContractStatusPill status={c.status} /></td>
                    <td><InvoicePill status={c.invoice_status} /></td>
                    <td><PaymentPill status={c.payment_status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <div className="card">
          <h2 className="section-title">New contract</h2>
          <form onSubmit={create}>
            <div className="field">
              <label>Lead *</label>
              <select
                required
                value={form.lead_id}
                onChange={(e) => setForm({ ...form, lead_id: e.target.value })}
              >
                <option value="" disabled>Select a lead…</option>
                {leads.map((l) => (
                  <option key={l.id} value={l.id}>
                    #{l.id} · {l.name} ({l.stage})
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label>Customer name *</label>
              <input
                required
                value={form.customer_name}
                onChange={(e) => setForm({ ...form, customer_name: e.target.value })}
                placeholder="John Tan"
              />
            </div>
            <div className="field">
              <label>Contract title *</label>
              <input
                required
                value={form.contract_title}
                onChange={(e) => setForm({ ...form, contract_title: e.target.value })}
                placeholder="Service Package A"
              />
            </div>
            <div className="field">
              <label>Amount *</label>
              <input
                required
                type="number"
                min="1"
                step="0.01"
                value={form.amount}
                onChange={(e) => setForm({ ...form, amount: e.target.value })}
                placeholder="50000"
              />
            </div>
            <div className="field">
              <label>Currency *</label>
              <input
                required
                maxLength={3}
                value={form.currency}
                onChange={(e) => setForm({ ...form, currency: e.target.value })}
                placeholder="MYR"
              />
            </div>
            <button className="btn btn-primary" disabled={busy || leads.length === 0} type="submit">
              Create contract
            </button>
            {leads.length === 0 && (
              <p className="muted" style={{ marginTop: 10 }}>Create a lead first.</p>
            )}
          </form>
        </div>
      </div>
      {node}
    </>
  );
}

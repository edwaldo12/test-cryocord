"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { LeadStagePill, shortDate } from "@/components/ui";
import { useToast } from "@/components/useToast";
import type { Lead, LeadStage } from "@/lib/types";

const MANUAL_STAGES: LeadStage[] = ["CONTACTED", "QUALIFIED", "NEGOTIATION"];
const ORDER: LeadStage[] = [
  "NEW", "CONTACTED", "QUALIFIED", "NEGOTIATION",
  "CONTRACT_CREATED", "SIGNED", "INVOICED", "PAID",
];

const empty = { name: "", email: "", phone: "", source: "", assigned_to: "" };

export default function LeadsPage() {
  const [leads, setLeads] = useState<Lead[]>([]);
  const [form, setForm] = useState({ ...empty });
  const [busy, setBusy] = useState(false);
  const { show, node } = useToast();

  const load = useCallback(async () => {
    try {
      setLeads(await api.listLeads());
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
      const body: Partial<Lead> = { name: form.name };
      for (const k of ["email", "phone", "source", "assigned_to"] as const) {
        if (form[k].trim()) (body as Record<string, string>)[k] = form[k].trim();
      }
      const lead = await api.createLead(body);
      show(`Lead "${lead.name}" created`);
      setForm({ ...empty });
      await load();
    } catch (e) {
      show((e as Error).message, true);
    } finally {
      setBusy(false);
    }
  };

  const advance = async (lead: Lead, stage: LeadStage) => {
    try {
      await api.updateLeadStage(lead.id, stage);
      show(`${lead.name} → ${stage}`);
      await load();
    } catch (e) {
      show((e as Error).message, true);
    }
  };

  const forwardOptions = (lead: Lead) =>
    MANUAL_STAGES.filter((s) => ORDER.indexOf(s) > ORDER.indexOf(lead.stage));

  return (
    <>
      <div className="page-head">
        <div>
          <h1 className="page-title">Leads</h1>
          <p className="page-subtitle">Capture prospects and move them through the pipeline.</p>
        </div>
      </div>

      <div className="grid grid-2">
        <div className="card card-pad-0">
          {leads.length === 0 ? (
            <div className="empty">No leads yet. Create one on the right.</div>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>Lead</th>
                  <th>Owner</th>
                  <th>Stage</th>
                  <th>Advance</th>
                </tr>
              </thead>
              <tbody>
                {leads.map((lead) => {
                  const options = forwardOptions(lead);
                  return (
                    <tr key={lead.id}>
                      <td>
                        <strong>{lead.name}</strong>
                        <div className="muted">{lead.email ?? lead.phone ?? "—"}</div>
                      </td>
                      <td>{lead.assigned_to ?? <span className="muted">unassigned</span>}</td>
                      <td><LeadStagePill stage={lead.stage} /></td>
                      <td>
                        {options.length ? (
                          <select
                            value=""
                            onChange={(e) => advance(lead, e.target.value as LeadStage)}
                          >
                            <option value="" disabled>
                              Move to…
                            </option>
                            {options.map((s) => (
                              <option key={s} value={s}>{s}</option>
                            ))}
                          </select>
                        ) : (
                          <span className="muted">system-driven</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>

        <div className="card">
          <h2 className="section-title">New lead</h2>
          <form onSubmit={create}>
            <div className="field">
              <label>Name *</label>
              <input
                required
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder="John Tan"
              />
            </div>
            <div className="field">
              <label>Email</label>
              <input
                type="email"
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
                placeholder="john@example.com"
              />
            </div>
            <div className="field">
              <label>Phone</label>
              <input
                value={form.phone}
                onChange={(e) => setForm({ ...form, phone: e.target.value })}
                placeholder="+60123456789"
              />
            </div>
            <div className="field">
              <label>Source</label>
              <input
                value={form.source}
                onChange={(e) => setForm({ ...form, source: e.target.value })}
                placeholder="website"
              />
            </div>
            <div className="field">
              <label>Assigned to</label>
              <input
                value={form.assigned_to}
                onChange={(e) => setForm({ ...form, assigned_to: e.target.value })}
                placeholder="salesperson_1"
              />
            </div>
            <button className="btn btn-primary" disabled={busy} type="submit">
              Create lead
            </button>
          </form>
        </div>
      </div>
      {node}
    </>
  );
}

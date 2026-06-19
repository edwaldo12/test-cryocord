import type { Contract, Health, Lead, LeadStage } from "./types";

const BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

class ApiError extends Error {
  constructor(message: string, public status: number) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    cache: "no-store",
  });
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      message = body?.error?.message ?? body?.detail?.[0]?.msg ?? message;
    } catch {
      /* ignore parse errors */
    }
    throw new ApiError(message, res.status);
  }
  return res.status === 204 ? (undefined as T) : ((await res.json()) as T);
}

export const api = {
  health: () => request<Health>("/health"),

  listLeads: () => request<Lead[]>("/leads"),
  getLead: (id: number) => request<Lead>(`/leads/${id}`),
  createLead: (body: Partial<Lead>) =>
    request<Lead>("/leads", { method: "POST", body: JSON.stringify(body) }),
  updateLeadStage: (id: number, stage: LeadStage) =>
    request<Lead>(`/leads/${id}/stage`, {
      method: "PATCH",
      body: JSON.stringify({ stage }),
    }),

  listContracts: () => request<Contract[]>("/contracts"),
  getContract: (id: number) => request<Contract>(`/contracts/${id}`),
  createContract: (body: {
    lead_id: number;
    customer_name: string;
    contract_title: string;
    amount: number;
    currency: string;
  }) => request<Contract>("/contracts", { method: "POST", body: JSON.stringify(body) }),
  signContract: (id: number) =>
    request<Contract>(`/contracts/${id}/sign`, { method: "POST" }),
  sendForSignature: (id: number) =>
    request<{ signing_url: string; contract: Contract }>(
      `/contracts/${id}/send-for-signature`,
      { method: "POST" }
    ),
  createPayment: (id: number) =>
    request<{ payment_url: string; contract: Contract }>(
      `/contracts/${id}/create-payment`,
      { method: "POST" }
    ),
  retryInvoice: (id: number) =>
    request<Contract>(`/contracts/${id}/retry-invoice`, { method: "POST" }),

  processOutbox: () => request<{ processed: number }>("/admin/process-outbox", { method: "POST" }),
  reconcile: () =>
    request<{
      scanned: number;
      recovered_invoices: number;
      requeued_jobs: number;
      payments_synced: number;
    }>("/admin/reconcile", { method: "POST" }),
};

export { ApiError };

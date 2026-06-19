import React from "react";
import type {
  ContractStatus,
  InvoiceStatus,
  LeadStage,
  PaymentStatus,
  SignatureStatus,
} from "@/lib/types";

type Tone = "neutral" | "accent" | "ok" | "warn" | "danger";

export function Pill({ tone, children }: { tone: Tone; children: React.ReactNode }) {
  return <span className={`pill pill-${tone}`}>{children}</span>;
}

const LEAD: Record<LeadStage, Tone> = {
  NEW: "neutral",
  CONTACTED: "accent",
  QUALIFIED: "accent",
  NEGOTIATION: "accent",
  CONTRACT_CREATED: "accent",
  SIGNED: "warn",
  INVOICED: "accent",
  PAID: "ok",
};

const CONTRACT: Record<ContractStatus, Tone> = {
  DRAFT: "neutral",
  SIGNED: "warn",
  INVOICED: "accent",
  PAID: "ok",
};

const SIGNATURE: Record<SignatureStatus, Tone> = {
  PENDING: "neutral",
  SENT: "warn",
  SIGNED: "ok",
  DECLINED: "danger",
};

const INVOICE: Record<InvoiceStatus, Tone> = {
  NONE: "neutral",
  PENDING: "warn",
  CREATED: "ok",
  FAILED: "danger",
};

const PAYMENT: Record<PaymentStatus, Tone> = {
  UNPAID: "warn",
  PAID: "ok",
};

export const LeadStagePill = ({ stage }: { stage: LeadStage }) => (
  <Pill tone={LEAD[stage]}>{stage}</Pill>
);
export const ContractStatusPill = ({ status }: { status: ContractStatus }) => (
  <Pill tone={CONTRACT[status]}>{status}</Pill>
);
export const SignaturePill = ({ status }: { status: SignatureStatus }) => (
  <Pill tone={SIGNATURE[status]}>{status}</Pill>
);
export const InvoicePill = ({ status }: { status: InvoiceStatus }) => (
  <Pill tone={INVOICE[status]}>{status}</Pill>
);
export const PaymentPill = ({ status }: { status: PaymentStatus }) => (
  <Pill tone={PAYMENT[status]}>{status}</Pill>
);

export function money(amount: number | null, currency: string): string {
  if (amount === null) return "—";
  try {
    return new Intl.NumberFormat("en-US", { style: "currency", currency }).format(amount);
  } catch {
    return `${currency} ${amount.toLocaleString()}`;
  }
}

export function shortDate(iso: string | null): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

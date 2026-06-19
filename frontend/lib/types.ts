export type LeadStage =
  | "NEW"
  | "CONTACTED"
  | "QUALIFIED"
  | "NEGOTIATION"
  | "CONTRACT_CREATED"
  | "SIGNED"
  | "INVOICED"
  | "PAID";

export type ContractStatus = "DRAFT" | "SIGNED" | "INVOICED" | "PAID";
export type SignatureStatus = "PENDING" | "SENT" | "SIGNED" | "DECLINED";
export type InvoiceStatus = "NONE" | "PENDING" | "CREATED" | "FAILED";
export type PaymentStatus = "UNPAID" | "PAID";

export interface Lead {
  id: number;
  name: string;
  email: string | null;
  phone: string | null;
  source: string | null;
  assigned_to: string | null;
  stage: LeadStage;
  created_at: string;
  updated_at: string;
}

export interface Contract {
  id: number;
  lead_id: number;
  customer_id: number;
  title: string;
  amount: number;
  currency: string;
  status: ContractStatus;
  signature_status: SignatureStatus;
  invoice_status: InvoiceStatus;
  payment_status: PaymentStatus;
  erpnext_invoice_id: string | null;
  signed_at: string | null;
  paid_amount: number | null;
  paid_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface Health {
  status: string;
  erpnext_mode: string;
  erpnext_reachable: boolean;
}

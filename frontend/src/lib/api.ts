export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";

export const invoiceFields = [
  "invoice_number",
  "invoice_date",
  "supplier_name",
  "customer_name",
  "subtotal",
  "tax",
  "total",
  "currency",
] as const;

export const providerNames = ["deepseek", "groq", "ollama"] as const;

export type AuthUser = {
  id: string;
  username: string;
  created_at: string;
};

export type AuthStatus = "loading" | "authenticated" | "anonymous";

export type InvoiceField = {
  value: string | number | null;
  confidence?: number | null;
  source?: string | null;
};

export type LineItem = {
  description?: InvoiceField;
  quantity?: InvoiceField;
  unit_price?: InvoiceField;
  amount?: InvoiceField;
};

export type Invoice = {
  invoice_number?: InvoiceField;
  invoice_date?: InvoiceField;
  supplier_name?: InvoiceField;
  customer_name?: InvoiceField;
  subtotal?: InvoiceField;
  tax?: InvoiceField;
  total?: InvoiceField;
  currency?: InvoiceField;
  line_items?: LineItem[];
};

export type ValidationIssue = {
  code: string;
  message: string;
  field?: string | null;
  severity?: string;
};

export type DocumentRecord = {
  id: string;
  filename: string;
  status: string;
  error?: string | null;
  invoice?: Invoice;
  validation_issues?: ValidationIssue[];
  created_at?: string;
  updated_at?: string;
};

export type OwnProviderName = "deepseek" | "groq" | "ollama";

export type ProviderView = {
  api_key_configured: boolean;
  api_key_hint: string | null;
  base_url: string;
  model: string;
};

export type BuiltinUsage = {
  daily_used: number;
  daily_remaining: number;
  minute_used: number;
  minute_remaining: number;
  day: string;
  minute: string;
  day_resets_at: string;
  minute_resets_at: string;
};

export type ProviderSettings = {
  mode: "builtin" | "own";
  provider: OwnProviderName | null;
  builtin: {
    available: boolean;
    provider: "deepseek";
    model: string;
    daily_limit: number;
    per_minute_limit: number;
    usage: BuiltinUsage;
  };
  providers: Record<OwnProviderName, ProviderView>;
};

export function isProcessing(status: string): boolean {
  return status === "queued" || status === "processing";
}

export function fieldText(field?: InvoiceField): string {
  if (!field || field.value === null || field.value === undefined || field.value === "") return "—";
  return String(field.value);
}

export function fieldHint(field?: InvoiceField): string | undefined {
  if (!field) return undefined;
  const parts: string[] = [];
  if (field.confidence !== null && field.confidence !== undefined) parts.push(`${Math.round(field.confidence * 100)}% confidence`);
  if (field.source) parts.push(`Source: ${field.source}`);
  return parts.length ? parts.join(" · ") : undefined;
}

export function errorDetail(body: unknown, fallback: string): string {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail?: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0];
      if (first && typeof first === "object" && "msg" in first) {
        return String((first as { msg: unknown }).msg);
      }
    }
  }
  return fallback;
}

export class ApiError extends Error {
  status: number;
  body: unknown;

  constructor(message: string, status: number, body: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.body = body;
  }
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`${API}${path}`, { ...init, credentials: "include" });
  const text = await response.text();
  let body: unknown = null;
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      body = text;
    }
  }
  if (!response.ok) {
    if (response.status === 401 && !path.startsWith("/auth/") && typeof window !== "undefined") {
      window.dispatchEvent(new Event("auth:unauthorized"));
    }
    throw new ApiError(errorDetail(body, `Request failed (${response.status})`), response.status, body);
  }
  return body as T;
}

export function statusLabel(status: string): string {
  return status.replaceAll("_", " ");
}

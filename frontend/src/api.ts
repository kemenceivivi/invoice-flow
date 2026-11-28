// Types mirror backend/app/api/schemas.py. Money in the original currency is a string,
// forint amounts are integers.

export type DocumentStatus =
  | "queued"
  | "processing"
  | "review"
  | "waiting_fx"
  | "completed"
  | "duplicate"
  | "error";

export type Direction = "incoming" | "outgoing";

export interface Issue {
  code: string;
  message: string;
  field?: string | null;
}

export interface Party {
  name: string | null;
  tax_id: string | null;
}

export interface PartnerRef {
  id: number | null;
  name: string;
}

export interface InvoiceOut {
  invoice_number: string | null;
  issuer: Party;
  buyer: Party;
  issue_date: string | null;
  fulfillment_date: string | null;
  due_date: string | null;
  direction: Direction | null;
  partner: PartnerRef | null;
  currency: string | null;
  gross_amount: string | null;
  fx_rate: string | null;
  fx_unit: number | null;
  fx_date: string | null;
  gross_huf: number | null;
}

export interface DocumentRow {
  id: number;
  filename: string;
  status: DocumentStatus;
  retryable: boolean;
  issues: Issue[];
  extraction_method: "rules" | "llm" | null;
  created_at: string;
  invoice: InvoiceOut | null;
  duplicate_of: number | null;
}

export interface ExtractedField {
  value: { type: "str" | "date" | "decimal"; value: string };
  raw: string;
  page: number;
  line_id: string;
  label: string | null;
  bbox: number[] | null;
}

export interface ExtractionJson {
  method: "rules" | "llm";
  kind: "invoice" | "credit_note" | "proforma";
  fields: Record<string, ExtractedField>;
  totals: Record<string, ExtractedField>;
  issues: { code: string; severity: string; message: string; field: string | null }[];
}

export interface DocumentDetail extends DocumentRow {
  extraction: { final: ExtractionJson | null; alternate: ExtractionJson | null } | null;
}

export interface MonthPoint {
  month: string;
  incoming: number;
  outgoing: number;
}

export interface PartnerTotal {
  id: number;
  name: string;
  name_variants: string[];
  incoming: number;
  outgoing: number;
}

export interface Report {
  months: MonthPoint[];
  partners: PartnerTotal[];
  excluded: { review: number; waiting_fx: number; error: number };
}

export interface Settings {
  llm_enabled: boolean;
  llm_model: string;
}

export type UploadOutcome = "accepted" | "requeued" | "already_uploaded" | "rejected";

export interface UploadFileResult {
  filename: string;
  document_id: number | null;
  outcome: UploadOutcome;
  status: DocumentStatus | null;
  error: { code: string; message: string } | null;
}

export interface UploadResponse {
  batch_id: string;
  files: UploadFileResult[];
}

export class ApiError extends Error {
  readonly code: string;
  readonly status: number;

  constructor(code: string, message: string, status: number) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, init);
  } catch {
    throw new ApiError("network", "A szerver nem érhető el.", 0);
  }
  if (!response.ok) {
    let code = "http_error";
    let message = `Hiba történt (HTTP ${response.status}).`;
    try {
      const body = (await response.json()) as { error?: { code?: string; message?: string } };
      code = body.error?.code ?? code;
      message = body.error?.message ?? message;
    } catch {
      // Not the unified error format: keep the generic message.
    }
    throw new ApiError(code, message, response.status);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export const fetchSettings = () => request<Settings>("/settings");
export const fetchDocuments = () => request<DocumentRow[]>("/documents");
export const fetchDocument = (id: number) => request<DocumentDetail>(`/documents/${id}`);
export const fetchReport = () => request<Report>("/report");

export function uploadFiles(files: File[]): Promise<UploadResponse> {
  const form = new FormData();
  for (const file of files) {
    form.append("files", file, file.name);
  }
  return request<UploadResponse>("/uploads", { method: "POST", body: form });
}

export const retryDocument = (id: number) =>
  request<{ status: string }>(`/documents/${id}/retry`, { method: "POST" });
export const retryFx = () => request<{ status: string }>("/fx/retry", { method: "POST" });
export const deleteDocument = (id: number) =>
  request<void>(`/documents/${id}`, { method: "DELETE" });
export const deleteAll = () => request<void>("/documents", { method: "DELETE" });
export const pdfUrl = (id: number) => `/api/documents/${id}/pdf`;

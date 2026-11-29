import type { DocumentRow, PartnerTotal, Report } from "./api";

export interface DocCounts {
  total: number;
  /** The backend is still working on these by itself. */
  pending: number;
  completed: number;
  review: number;
  waitingFx: number;
  duplicate: number;
  error: number;
}

/** Mirrors the polling rule in useAppData: a fresh FX wait is still in progress. */
export function isPending(d: DocumentRow): boolean {
  return (
    d.status === "queued" ||
    d.status === "processing" ||
    (d.status === "waiting_fx" && d.issues.length === 0)
  );
}

export function countDocuments(documents: DocumentRow[]): DocCounts {
  const count = (pred: (d: DocumentRow) => boolean) => documents.filter(pred).length;
  return {
    total: documents.length,
    pending: count(isPending),
    completed: count((d) => d.status === "completed"),
    review: count((d) => d.status === "review"),
    waitingFx: count((d) => d.status === "waiting_fx"),
    duplicate: count((d) => d.status === "duplicate"),
    error: count((d) => d.status === "error"),
  };
}

/** Documents that need the user's attention. */
export function isProblem(d: DocumentRow): boolean {
  return d.status === "error" || d.status === "review" || (d.status === "waiting_fx" && !isPending(d));
}

export interface Totals {
  incoming: number;
  outgoing: number;
}

/** Sums of whole forints, so number addition is exact. */
export function reportTotals(report: Report): Totals {
  return {
    incoming: report.partners.reduce((sum, p) => sum + p.incoming, 0),
    outgoing: report.partners.reduce((sum, p) => sum + p.outgoing, 0),
  };
}

export interface PartnerMeta {
  taxId: string | null;
  invoices: number;
}

/** Tax id and completed invoice count per partner, from the invoices behind the report. */
export function partnerMeta(documents: DocumentRow[], partners: PartnerTotal[]): Map<number, PartnerMeta> {
  const meta = new Map<number, PartnerMeta>(partners.map((p) => [p.id, { taxId: null, invoices: 0 }]));
  for (const { status, invoice } of documents) {
    if (status !== "completed" || !invoice || invoice.partner?.id == null) continue;
    const entry = meta.get(invoice.partner.id);
    if (!entry) continue;
    entry.invoices += 1;
    const other = invoice.direction === "incoming" ? invoice.issuer : invoice.buyer;
    entry.taxId ??= other.tax_id;
  }
  return meta;
}

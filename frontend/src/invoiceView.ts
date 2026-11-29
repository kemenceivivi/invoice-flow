/** Filtering, sorting and paging of the invoice list (pure functions, no DOM). */
import type { Direction, DocumentRow, DocumentStatus } from "./api";
import { STATUS_LABELS, collator } from "./format";

export const PAGE_SIZE = 25;

type SortValue = (d: DocumentRow) => string | number;

export interface Column {
  key: string;
  label: string;
  num?: boolean;
  className?: string;
  value: SortValue;
}

export interface InvoiceView {
  q: string;
  dir: "" | Direction;
  status: "" | DocumentStatus;
  partner: string;
  currency: string;
  month: string;
  sort: string;
  order: "asc" | "desc";
  page: number;
}

export const DEFAULT_VIEW: InvoiceView = {
  q: "",
  dir: "",
  status: "",
  partner: "",
  currency: "",
  month: "",
  sort: "due",
  order: "asc",
  page: 1,
};

export const COLUMNS: Column[] = [
  { key: "number", label: "Számlaszám", value: (d) => d.invoice?.invoice_number ?? "" },
  { key: "direction", label: "Irány", value: (d) => d.invoice?.direction ?? "" },
  { key: "issuer", label: "Kiállító (eladó)", value: (d) => d.invoice?.issuer.name ?? "" },
  { key: "buyer", label: "Vevő", value: (d) => d.invoice?.buyer.name ?? "" },
  { key: "issue", label: "Kiállítás", value: (d) => d.invoice?.issue_date ?? "" },
  { key: "fulfillment", label: "Teljesítés", value: (d) => d.invoice?.fulfillment_date ?? "" },
  { key: "due", label: "Fiz. határidő", value: (d) => d.invoice?.due_date ?? "" },
  { key: "partner", label: "Partner", value: (d) => d.invoice?.partner?.name ?? "" },
  {
    key: "amount",
    label: "Bruttó (eredeti)",
    num: true,
    value: (d) => Number(d.invoice?.gross_amount ?? Number.NEGATIVE_INFINITY),
  },
  { key: "rate", label: "MNB-árfolyam", num: true, value: (d) => Number(d.invoice?.fx_rate ?? 0) },
  { key: "fxdate", label: "Árf. dátuma", value: (d) => d.invoice?.fx_date ?? "" },
  { key: "file", label: "Forrásfájl (PDF)", value: (d) => d.filename },
  {
    key: "huf",
    label: "Bruttó HUF",
    num: true,
    className: "pin-huf",
    value: (d) => d.invoice?.gross_huf ?? Number.NEGATIVE_INFINITY,
  },
  { key: "status", label: "Állapot", className: "pin-status", value: (d) => STATUS_LABELS[d.status] },
];

export const SORT_OPTIONS: [string, string][] = [
  ["due:asc", "Határidő szerint ↑"],
  ["due:desc", "Határidő szerint ↓"],
  ["huf:desc", "Forintösszeg ↓"],
  ["huf:asc", "Forintösszeg ↑"],
  ["number:asc", "Számlaszám A–Z"],
  ["partner:asc", "Partner A–Z"],
];

const uniqueSorted = (
  values: (string | null | undefined)[],
  compare?: (a: string, b: string) => number,
): string[] => [...new Set(values.filter((v): v is string => Boolean(v)))].sort(compare);

export interface FilterOptions {
  partners: string[];
  currencies: string[];
  months: string[];
  statuses: DocumentStatus[];
}

export function filterOptions(documents: DocumentRow[]): FilterOptions {
  const present = new Set(documents.map((d) => d.status));
  return {
    partners: uniqueSorted(documents.map((d) => d.invoice?.partner?.name), collator.compare),
    currencies: uniqueSorted(documents.map((d) => d.invoice?.currency)),
    months: uniqueSorted(documents.map((d) => d.invoice?.due_date?.slice(0, 7))),
    statuses: (Object.keys(STATUS_LABELS) as DocumentStatus[]).filter((s) => present.has(s)),
  };
}

/** A selected value that no longer occurs in the data falls back to "all". */
export const sanitizeView = (view: InvoiceView, opts: FilterOptions): InvoiceView => ({
  ...view,
  partner: opts.partners.includes(view.partner) ? view.partner : "",
  currency: opts.currencies.includes(view.currency) ? view.currency : "",
  month: opts.months.includes(view.month) ? view.month : "",
  status: view.status && opts.statuses.includes(view.status) ? view.status : "",
});

export function filterAndSort(documents: DocumentRow[], view: InvoiceView): DocumentRow[] {
  const q = view.q.trim().toLowerCase();
  const rows = documents.filter((d) => {
    const inv = d.invoice;
    if (view.status && d.status !== view.status) return false;
    if (view.dir && inv?.direction !== view.dir) return false;
    if (view.partner && inv?.partner?.name !== view.partner) return false;
    if (view.currency && inv?.currency !== view.currency) return false;
    if (view.month && inv?.due_date?.slice(0, 7) !== view.month) return false;
    if (!q) return true;
    const haystack = [
      d.filename,
      inv?.invoice_number,
      inv?.issuer.name,
      inv?.issuer.tax_id,
      inv?.buyer.name,
      inv?.buyer.tax_id,
      inv?.partner?.name,
      inv?.currency,
    ];
    return haystack.filter(Boolean).join(" ").toLowerCase().includes(q);
  });
  const column = COLUMNS.find((c) => c.key === view.sort);
  if (!column) return rows;
  const sign = view.order === "asc" ? 1 : -1;
  return rows.sort((a, b) => {
    const x = column.value(a);
    const y = column.value(b);
    // -Infinity marks a missing amount: Infinity - Infinity would be NaN.
    const order =
      typeof x === "number" && typeof y === "number"
        ? x === y
          ? 0
          : x < y
            ? -1
            : 1
        : collator.compare(String(x), String(y));
    return sign * order || a.id - b.id;
  });
}

export interface Page {
  rows: DocumentRow[];
  page: number;
  pages: number;
  start: number;
}

export function paginate(rows: DocumentRow[], page: number): Page {
  const pages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
  const current = Math.min(Math.max(1, page), pages);
  const start = (current - 1) * PAGE_SIZE;
  return { rows: rows.slice(start, start + PAGE_SIZE), page: current, pages, start };
}

/** Page buttons: first, last and the neighbours of the current page; null marks a gap. */
export function pagerItems(page: number, pages: number): (number | null)[] {
  const numbers = [...new Set([1, pages, page - 1, page, page + 1])]
    .filter((n) => n >= 1 && n <= pages)
    .sort((a, b) => a - b);
  const items: (number | null)[] = [];
  numbers.forEach((n, i) => {
    const previous = numbers[i - 1];
    if (previous !== undefined && n - previous > 1) items.push(null);
    items.push(n);
  });
  return items;
}

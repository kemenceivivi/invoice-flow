import type { DocumentStatus } from "./api";

const hufFormat = new Intl.NumberFormat("hu-HU", { maximumFractionDigits: 0 });

/** "1 234 567 Ft" */
export function formatHuf(n: number): string {
  return `${hufFormat.format(n)} Ft`;
}

/** An original-currency amount ("1234.56") with Hungarian grouping: "1 234,56 EUR". */
export function formatAmount(s: string, currency: string): string {
  const [whole = "0", fraction] = s.replace(/^-/, "").split(".");
  const grouped = hufFormat.format(Number(whole));
  const sign = s.startsWith("-") ? "−" : "";
  return `${sign}${grouped}${fraction ? `,${fraction}` : ""} ${currency}`;
}

/** "2026-03-15" -> "2026.03.15." */
export function formatDate(iso: string): string {
  const [y, m, d] = iso.split("-");
  return y && m && d ? `${y}.${m}.${d}.` : iso;
}

/** An MNB rate as quoted, with the unit when it is not 1: "245,12 / 100". */
export function formatRate(rate: string, unit: number | null): string {
  const text = rate.replace(".", ",");
  return unit && unit !== 1 ? `${text} / ${unit}` : text;
}

export const STATUS_LABELS: Record<DocumentStatus, string> = {
  queued: "Sorban áll",
  processing: "Feldolgozás alatt",
  review: "Ellenőrzendő",
  waiting_fx: "Árfolyamra vár",
  completed: "Kész",
  duplicate: "Duplikátum",
  error: "Hibás",
};

export const hufNumber = hufFormat;
export const hufCompact = new Intl.NumberFormat("hu-HU", {
  notation: "compact",
  maximumFractionDigits: 1,
});
export const collator = new Intl.Collator("hu", { sensitivity: "base", numeric: true });

/** "+1 234 Ft" / "-1 234 Ft" */
export function formatSigned(n: number): string {
  return `${n > 0 ? "+" : ""}${formatHuf(n)}`;
}

export function methodText(method: "rules" | "llm" | null): string {
  if (method === "rules") return "Szabályalapú";
  if (method === "llm") return "LLM-tartalék";
  return "–";
}

import { useEffect, useState } from "react";
import { fetchDocument, type DocumentDetail as Detail, type ExtractedField } from "../api";
import { formatDate } from "../format";

const FIELD_LABELS: Record<string, string> = {
  invoice_number: "Számlaszám",
  issuer_name: "Kiállító neve",
  issuer_tax_id: "Kiállító adószáma",
  buyer_name: "Vevő neve",
  buyer_tax_id: "Vevő adószáma",
  issue_date: "Kiállítás",
  fulfillment_date: "Teljesítés",
  due_date: "Fizetési határidő",
  currency: "Pénznem",
  gross_amount: "Bruttó végösszeg",
  net: "Nettó összesen",
  vat: "ÁFA összesen",
};

function shown(f: ExtractedField): string {
  return f.value.type === "date" ? formatDate(f.value.value) : f.value.value;
}

interface Props {
  id: number;
  onOpenDocument(id: number): void;
}

export default function DocumentDetail({ id, onOpenDocument }: Props) {
  const [detail, setDetail] = useState<Detail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchDocument(id)
      .then(setDetail)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Hiba."));
  }, [id]);

  if (error) return <p className="error">{error}</p>;
  if (!detail) return <p className="note">Betöltés…</p>;

  const final = detail.extraction?.final ?? null;
  const entries = final ? [...Object.entries(final.fields), ...Object.entries(final.totals)] : [];
  const reasons = [
    ...detail.issues,
    ...(final?.issues ?? []).filter(
      (i) => i.severity === "info" && !detail.issues.some((d) => d.code === i.code),
    ),
  ];

  return (
    <div className="detail">
      <p>
        Kinyerési mód:{" "}
        <strong>
          {detail.extraction_method === "llm"
            ? "LLM"
            : detail.extraction_method === "rules"
              ? "szabályok"
              : "–"}
        </strong>
        {detail.duplicate_of !== null && (
          <>
            {" · "}Duplikátum, az eredeti:{" "}
            <a
              href={`#doc-${detail.duplicate_of}`}
              onClick={() => onOpenDocument(detail.duplicate_of as number)}
            >
              #{detail.duplicate_of}
            </a>
          </>
        )}
      </p>
      {reasons.length > 0 && (
        <ul>
          {reasons.map((i, n) => (
            <li key={`${i.code}-${n}`}>
              {i.message}
              {i.field ? ` (${FIELD_LABELS[i.field] ?? i.field})` : ""}
            </li>
          ))}
        </ul>
      )}
      {entries.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>Mező</th>
              <th>Érték</th>
              <th>Nyers szöveg</th>
              <th>Oldal</th>
              <th>Sor</th>
              <th>Címke</th>
            </tr>
          </thead>
          <tbody>
            {entries.map(([name, f]) => (
              <tr key={name}>
                <td>{FIELD_LABELS[name] ?? name}</td>
                <td>{shown(f)}</td>
                <td>{f.raw}</td>
                <td>{f.page || "–"}</td>
                <td>{f.line_id || "–"}</td>
                <td>{f.label ?? "–"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

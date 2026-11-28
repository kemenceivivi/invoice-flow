import { Fragment, useMemo, useState } from "react";
import {
  deleteAll,
  deleteDocument,
  pdfUrl,
  retryDocument,
  retryFx,
  type Direction,
  type DocumentRow,
  type DocumentStatus,
} from "../api";
import {
  DIRECTION_LABELS,
  STATUS_LABELS,
  formatAmount,
  formatDate,
  formatHuf,
  formatRate,
} from "../format";
import DocumentDetail from "./DocumentDetail";

interface Column {
  key: string;
  title: string;
  num?: boolean;
  sort(d: DocumentRow): string | number;
  cell(d: DocumentRow): React.ReactNode;
}

const dash = "–";
const date = (s: string | null | undefined) => (s ? formatDate(s) : dash);

const COLUMNS: Column[] = [
  {
    key: "number",
    title: "Számlaszám",
    sort: (d) => d.invoice?.invoice_number ?? "",
    cell: (d) => d.invoice?.invoice_number ?? <span className="note">{d.filename}</span>,
  },
  {
    key: "issuer",
    title: "Kiállító",
    sort: (d) => d.invoice?.issuer.name ?? "",
    cell: (d) => party(d.invoice?.issuer),
  },
  {
    key: "buyer",
    title: "Vevő",
    sort: (d) => d.invoice?.buyer.name ?? "",
    cell: (d) => party(d.invoice?.buyer),
  },
  {
    key: "issue",
    title: "Kiállítás",
    sort: (d) => d.invoice?.issue_date ?? "",
    cell: (d) => date(d.invoice?.issue_date),
  },
  {
    key: "fulfillment",
    title: "Teljesítés",
    sort: (d) => d.invoice?.fulfillment_date ?? "",
    cell: (d) => date(d.invoice?.fulfillment_date),
  },
  {
    key: "due",
    title: "Határidő",
    sort: (d) => d.invoice?.due_date ?? "",
    cell: (d) => date(d.invoice?.due_date),
  },
  {
    key: "direction",
    title: "Irány",
    sort: (d) => d.invoice?.direction ?? "",
    cell: (d) => (d.invoice?.direction ? DIRECTION_LABELS[d.invoice.direction] : dash),
  },
  {
    key: "partner",
    title: "Partner",
    sort: (d) => d.invoice?.partner?.name ?? "",
    cell: (d) => d.invoice?.partner?.name ?? dash,
  },
  {
    key: "amount",
    title: "Eredeti összeg",
    num: true,
    sort: (d) => Number(d.invoice?.gross_amount ?? Number.NEGATIVE_INFINITY),
    cell: (d) =>
      d.invoice?.gross_amount && d.invoice.currency
        ? formatAmount(d.invoice.gross_amount, d.invoice.currency)
        : dash,
  },
  {
    key: "rate",
    title: "MNB-árfolyam",
    num: true,
    sort: (d) => Number(d.invoice?.fx_rate ?? 0),
    cell: (d) => (d.invoice?.fx_rate ? formatRate(d.invoice.fx_rate, d.invoice.fx_unit) : dash),
  },
  {
    key: "fxdate",
    title: "Árfolyamnap",
    sort: (d) => d.invoice?.fx_date ?? "",
    cell: (d) => date(d.invoice?.fx_date),
  },
  {
    key: "huf",
    title: "Forintösszeg",
    num: true,
    sort: (d) => d.invoice?.gross_huf ?? Number.NEGATIVE_INFINITY,
    cell: (d) => (d.invoice?.gross_huf != null ? formatHuf(d.invoice.gross_huf) : dash),
  },
  {
    key: "status",
    title: "Állapot",
    sort: (d) => STATUS_LABELS[d.status],
    cell: (d) => (
      <span className={`status ${d.status}`} title={d.issues.map((i) => i.message).join("\n")}>
        {STATUS_LABELS[d.status]}
      </span>
    ),
  },
];

function party(p: { name: string | null; tax_id: string | null } | undefined) {
  if (!p || (!p.name && !p.tax_id)) return dash;
  return (
    <>
      {p.name ?? dash}
      <br />
      <span className="note">{p.tax_id ?? dash}</span>
    </>
  );
}

interface Props {
  documents: DocumentRow[];
  onChanged(): Promise<void>;
}

export default function InvoiceTable({ documents, onChanged }: Props) {
  const [status, setStatus] = useState<DocumentStatus | "">("");
  const [direction, setDirection] = useState<Direction | "">("");
  const [sortKey, setSortKey] = useState("due");
  const [ascending, setAscending] = useState(true);
  const [open, setOpen] = useState<number | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const rows = useMemo(() => {
    const column = COLUMNS.find((c) => c.key === sortKey) ?? COLUMNS[0]!;
    const filtered = documents.filter(
      (d) => (!status || d.status === status) && (!direction || d.invoice?.direction === direction),
    );
    return filtered.sort((a, b) => {
      const x = column.sort(a);
      const y = column.sort(b);
      const order = x < y ? -1 : x > y ? 1 : a.id - b.id;
      return ascending ? order : -order;
    });
  }, [documents, status, direction, sortKey, ascending]);

  async function act(action: () => Promise<unknown>) {
    setMessage(null);
    try {
      await action();
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "A művelet nem sikerült.");
    }
    await onChanged();
  }

  function sortBy(key: string) {
    if (key === sortKey) setAscending(!ascending);
    else {
      setSortKey(key);
      setAscending(true);
    }
  }

  const hasWaitingFx = documents.some((d) => d.status === "waiting_fx");

  return (
    <>
      <div className="toolbar">
        <label>
          Állapot:{" "}
          <select value={status} onChange={(e) => setStatus(e.target.value as DocumentStatus | "")}>
            <option value="">mind</option>
            {Object.entries(STATUS_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Irány:{" "}
          <select value={direction} onChange={(e) => setDirection(e.target.value as Direction | "")}>
            <option value="">mind</option>
            <option value="incoming">Bejövő</option>
            <option value="outgoing">Kimenő</option>
          </select>
        </label>
        <span className="note">
          {rows.length} / {documents.length} dokumentum
        </span>
        {hasWaitingFx && (
          <button className="secondary" onClick={() => void act(retryFx)}>
            Árfolyam újrapróbálása
          </button>
        )}
        {documents.length > 0 && (
          <button
            className="danger"
            onClick={() => {
              if (window.confirm("Minden dokumentum és számla törlődik. Folytatod?")) {
                void act(deleteAll);
              }
            }}
          >
            Összes törlése
          </button>
        )}
      </div>
      {message && <p className="error">{message}</p>}
      {documents.length === 0 ? (
        <p className="empty">Még nincs feltöltött számla.</p>
      ) : (
        <div className="scroll">
          <table className="invoices">
            <thead>
              <tr>
                {COLUMNS.map((c) => (
                  <th key={c.key} className={c.num ? "num" : undefined} onClick={() => sortBy(c.key)}>
                    {c.title}
                    {c.key === sortKey ? (ascending ? " ▲" : " ▼") : ""}
                  </th>
                ))}
                <th>Műveletek</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((d) => (
                <Fragment key={d.id}>
                  <tr id={`doc-${d.id}`} className={open === d.id ? "selected" : undefined}>
                    {COLUMNS.map((c) => (
                      <td key={c.key} className={c.num ? "num" : undefined}>
                        {c.cell(d)}
                      </td>
                    ))}
                    <td>
                      <div className="toolbar">
                        <button
                          className="secondary"
                          onClick={() => setOpen(open === d.id ? null : d.id)}
                        >
                          {open === d.id ? "Bezár" : "Részletek"}
                        </button>
                        <a href={pdfUrl(d.id)} target="_blank" rel="noreferrer">
                          PDF
                        </a>
                        {d.status === "error" && d.retryable && (
                          <button onClick={() => void act(() => retryDocument(d.id))}>
                            Újrapróbálás
                          </button>
                        )}
                        <button
                          className="danger"
                          onClick={() => {
                            if (window.confirm(`Törlöd: ${d.filename}?`)) {
                              void act(() => deleteDocument(d.id));
                            }
                          }}
                        >
                          Törlés
                        </button>
                      </div>
                    </td>
                  </tr>
                  {open === d.id && (
                    <tr>
                      <td colSpan={COLUMNS.length + 1}>
                        <DocumentDetail id={d.id} onOpenDocument={setOpen} />
                      </td>
                    </tr>
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

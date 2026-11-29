import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  deleteDocument,
  fetchDocument,
  pdfUrl,
  retryDocument,
  type DocumentDetail,
  type DocumentRow,
  type ExtractedField,
  type Party,
} from "../api";
import { formatAmount, formatDate, formatHuf, formatRate, methodText } from "../format";
import { Icon } from "./Icon";
import { useToast } from "./Toasts";
import { DirectionPill, KeyValues, StatusBadge } from "./ui";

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

const DASH = "–";
const date = (iso: string | null) => (iso ? formatDate(iso) : DASH);

function shown(f: ExtractedField): string {
  return f.value.type === "date" ? formatDate(f.value.value) : f.value.value;
}

const Section = ({ title, children }: { title: string; children: ReactNode }) => (
  <section>
    <h3 className="drawer__section-title">{title}</h3>
    {children}
  </section>
);

const PartyCell = ({ party }: { party: Party }) => (
  <>
    {party.name ?? DASH}
    <br />
    <span className="muted">{party.tax_id ?? "adószám nélkül"}</span>
  </>
);

/** Extracted values with their place on the page, plus the reasons behind the status. */
function Evidence({ row, onOpen }: { row: DocumentRow; onOpen(id: number): void }) {
  const [detail, setDetail] = useState<DocumentDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let current = true;
    setError(null);
    fetchDocument(row.id)
      .then((d) => current && setDetail(d))
      .catch((e: unknown) => current && setError(e instanceof Error ? e.message : "Hiba."));
    return () => {
      current = false;
    };
  }, [row.id, row.status]);

  if (error) return <p className="text-danger">{error}</p>;
  if (!detail || detail.id !== row.id) return <div className="skeleton skeleton--block" />;

  const final = detail.extraction?.final ?? null;
  const entries = final ? [...Object.entries(final.fields), ...Object.entries(final.totals)] : [];
  const reasons = [
    ...detail.issues,
    ...(final?.issues ?? []).filter(
      (i) => i.severity === "info" && !detail.issues.some((d) => d.code === i.code),
    ),
  ];
  const duplicateOf = detail.duplicate_of;

  return (
    <>
      {duplicateOf !== null && (
        <p className="note">
          <Icon name="copy" />
          <span>
            Duplikátum, az eredeti:{" "}
            <button type="button" className="link-inline" onClick={() => onOpen(duplicateOf)}>
              #{duplicateOf}
            </button>
          </span>
        </p>
      )}
      {reasons.length > 0 && (
        <Section title="Megjegyzések">
          <ul className="warn-list">
            {reasons.map((i, n) => (
              <li key={`${i.code}-${n}`}>
                {i.message}
                {i.field ? ` (${FIELD_LABELS[i.field] ?? i.field})` : ""}
              </li>
            ))}
          </ul>
        </Section>
      )}
      {entries.length > 0 && (
        <Section title="Mezők forrása">
          <div className="table-scroll" tabIndex={0} aria-label="Mezők forrása">
            <table className="source-table">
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
                    <td>{f.page || DASH}</td>
                    <td>{f.line_id || DASH}</td>
                    <td>{f.label ?? DASH}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      )}
    </>
  );
}

function InvoiceSections({ row }: { row: DocumentRow }) {
  const inv = row.invoice;
  if (!inv) return null;
  const gross = inv.gross_amount && inv.currency ? formatAmount(inv.gross_amount, inv.currency) : DASH;
  return (
    <>
      <div className="drawer__amount">
        <div>
          <div className="drawer__amount-label">Bruttó (eredeti)</div>
          <div className="drawer__amount-value">{gross}</div>
        </div>
        <div>
          <div className="drawer__amount-label">Bruttó HUF</div>
          <div className="drawer__amount-value">
            {inv.gross_huf === null ? DASH : formatHuf(inv.gross_huf)}
          </div>
        </div>
      </div>
      <Section title="Felek">
        <KeyValues
          pairs={[
            ["Kiállító (eladó)", <PartyCell party={inv.issuer} />],
            ["Vevő", <PartyCell party={inv.buyer} />],
            ["Partner", inv.partner?.name ?? DASH],
          ]}
        />
      </Section>
      <Section title="Dátumok">
        <KeyValues
          pairs={[
            ["Kiállítás", date(inv.issue_date)],
            ["Teljesítés", date(inv.fulfillment_date)],
            ["Fizetési határidő", date(inv.due_date)],
          ]}
        />
      </Section>
      {inv.currency !== null && inv.currency !== "HUF" && (
        <Section title="Átváltás forintra">
          <KeyValues
            pairs={[
              ["MNB-árfolyam", inv.fx_rate ? formatRate(inv.fx_rate, inv.fx_unit) : DASH],
              ["Árfolyam dátuma", date(inv.fx_date)],
            ]}
          />
        </Section>
      )}
    </>
  );
}

interface Props {
  row: DocumentRow | null;
  onClose(): void;
  onOpen(id: number): void;
  onChanged(): Promise<void>;
}

/** Document side panel (modal: focus stays inside, Escape and the backdrop close it). */
export default function InvoiceDrawer({ row, onClose, onOpen, onChanged }: Props) {
  const drawerRef = useRef<HTMLElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const open = row !== null;

  useEffect(() => {
    if (!open) return;
    const returnFocus = document.activeElement;
    document.body.classList.add("is-locked");
    closeRef.current?.focus();
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      if (e.key !== "Tab" || !drawerRef.current) return;
      const focusable = [
        ...drawerRef.current.querySelectorAll<HTMLElement>("button:not(:disabled), a[href], [tabindex='0']"),
      ];
      const first = focusable[0];
      const last = focusable.at(-1);
      if (!first || !last) return;
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.body.classList.remove("is-locked");
      if (returnFocus instanceof HTMLElement) returnFocus.focus();
    };
  }, [open, onClose]);

  async function act(action: () => Promise<unknown>, done: string, close: boolean) {
    setBusy(true);
    try {
      await action();
      toast(done, "success");
      if (close) onClose();
    } catch (e) {
      toast(e instanceof Error ? e.message : "A művelet nem sikerült.", "danger", 7000);
    } finally {
      setBusy(false);
      await onChanged();
    }
  }

  return (
    <>
      <div className="drawer-backdrop" hidden={!open} onClick={onClose} />
      <aside
        className="drawer"
        ref={drawerRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="drawer-title"
        hidden={!open}
      >
        <div className="drawer__header">
          <div>
            <p className="eyebrow">Számla részletei</p>
            <h2 className="drawer__title" id="drawer-title">
              {row ? (row.invoice?.invoice_number ?? row.filename) : ""}
            </h2>
          </div>
          <button type="button" className="icon-btn" ref={closeRef} onClick={onClose} aria-label="Bezárás">
            <Icon name="x" />
          </button>
        </div>
        {row && (
          <div className="drawer__body">
            <div className="chips" style={{ marginTop: 0 }}>
              <StatusBadge status={row.status} />
              {row.invoice?.direction && <DirectionPill direction={row.invoice.direction} />}
              <span className="badge badge--neutral">Kinyerés: {methodText(row.extraction_method)}</span>
            </div>
            <div className="drawer__actions">
              <a className="btn btn--ghost" href={pdfUrl(row.id)} target="_blank" rel="noreferrer">
                <Icon name="file-text" />
                PDF megnyitása
              </a>
              {row.status === "error" && row.retryable && (
                <button
                  type="button"
                  className="btn btn--ghost"
                  disabled={busy}
                  onClick={() => void act(() => retryDocument(row.id), "A fájl újra sorba került.", false)}
                >
                  <Icon name="refresh-cw" />
                  Újrapróbálás
                </button>
              )}
              <button
                type="button"
                className="btn btn--danger-outline"
                disabled={busy}
                onClick={() => {
                  if (window.confirm(`Törlöd: ${row.filename}?`)) {
                    void act(() => deleteDocument(row.id), "A dokumentum törölve.", true);
                  }
                }}
              >
                <Icon name="trash-2" />
                Törlés
              </button>
            </div>
            <InvoiceSections row={row} />
            <Section title="Forrás">
              <KeyValues pairs={[["PDF-fájl", row.filename]]} />
            </Section>
            <Evidence row={row} onOpen={onOpen} />
          </div>
        )}
      </aside>
    </>
  );
}

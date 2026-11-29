import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type MouseEvent } from "react";
import { pdfUrl, type DocumentRow, type Party } from "../api";
import { CARDS_LAYOUT_QUERY, scrollBehavior } from "../dom";
import { STATUS_LABELS, formatAmount, formatDate, formatHuf, formatRate } from "../format";
import { useMediaQuery } from "../hooks/useMediaQuery";
import {
  COLUMNS,
  DEFAULT_VIEW,
  SORT_OPTIONS,
  filterAndSort,
  filterOptions,
  pagerItems,
  paginate,
  sanitizeView,
  type InvoiceView,
} from "../invoiceView";
import { Icon } from "./Icon";
import { DirectionPill, EmptyState, KeyValues, Skeleton, StatusBadge } from "./ui";

const DASH = "–";
const date = (iso: string | null | undefined) => (iso ? formatDate(iso) : DASH);
const rate = (d: DocumentRow) => (d.invoice?.fx_rate ? formatRate(d.invoice.fx_rate, d.invoice.fx_unit) : DASH);
const gross = (d: DocumentRow) =>
  d.invoice?.gross_amount && d.invoice.currency
    ? formatAmount(d.invoice.gross_amount, d.invoice.currency)
    : DASH;
const huf = (d: DocumentRow) => (d.invoice?.gross_huf != null ? formatHuf(d.invoice.gross_huf) : DASH);
const title = (d: DocumentRow) => d.invoice?.invoice_number ?? d.filename;
const messages = (d: DocumentRow) => d.issues.map((i) => i.message).join("\n");

const PartyCell = ({ party }: { party: Party | undefined }) => (
  <>
    <span className="party truncate" title={party?.name ?? ""}>
      {party?.name ?? DASH}
    </span>
    {party?.tax_id && <span className="party-tax">{party.tax_id}</span>}
  </>
);

/** The row itself opens the panel, the link must not. */
const stop = (e: MouseEvent | KeyboardEvent) => e.stopPropagation();

const PdfLink = ({ d }: { d: DocumentRow }) => (
  <a
    className="source-file"
    href={pdfUrl(d.id)}
    target="_blank"
    rel="noreferrer"
    title={d.filename}
    onClick={stop}
    onKeyDown={stop}
  >
    <Icon name="file-text" />
    <span className="truncate">{d.filename}</span>
  </a>
);

interface RowProps {
  d: DocumentRow;
  onOpen(id: number): void;
}

function Row({ d, onOpen }: RowProps) {
  const inv = d.invoice;
  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      onOpen(d.id);
    }
  };
  return (
    <tr tabIndex={0} aria-label={`${title(d)} részletei`} onClick={() => onOpen(d.id)} onKeyDown={onKeyDown}>
      <td>
        {inv?.invoice_number ? (
          <span className="inv-number">{inv.invoice_number}</span>
        ) : (
          <span className="muted">{DASH}</span>
        )}
        {d.extraction_method === "llm" && (
          <>
            {" "}
            <span className="badge badge--accent" title="LLM-tartalékkal kinyerve">
              LLM
            </span>
          </>
        )}
      </td>
      <td>
        <DirectionPill direction={inv?.direction} />
      </td>
      <td>
        <PartyCell party={inv?.issuer} />
      </td>
      <td>
        <PartyCell party={inv?.buyer} />
      </td>
      <td className="nowrap num">{date(inv?.issue_date)}</td>
      <td className="nowrap num">{date(inv?.fulfillment_date)}</td>
      <td className="nowrap num">{date(inv?.due_date)}</td>
      <td>
        <span className="party truncate" title={inv?.partner?.name}>
          {inv?.partner?.name ?? DASH}
        </span>
      </td>
      <td className="num-col num nowrap">{gross(d)}</td>
      <td className="num-col num nowrap">{rate(d)}</td>
      <td className="nowrap num">{date(inv?.fx_date)}</td>
      <td className="cell-source">
        <PdfLink d={d} />
      </td>
      <td className="num-col num nowrap amount-huf pin-huf">{huf(d)}</td>
      <td className="pin-status">
        <StatusBadge status={d.status} title={messages(d)} />
      </td>
    </tr>
  );
}

function Card({ d, onOpen }: RowProps) {
  const inv = d.invoice;
  const side = inv?.direction === "incoming" ? " inv-card--in" : inv?.direction === "outgoing" ? " inv-card--out" : "";
  return (
    <li className={`inv-card${side}`}>
      <details>
        <summary className="inv-card__summary">
          <span className="inv-card__top">
            <span className="inv-number">{title(d)}</span>
            <DirectionPill direction={inv?.direction} />
          </span>
          <span className="inv-card__partner">{inv?.partner?.name ?? DASH}</span>
          <span>
            <StatusBadge status={d.status} title={messages(d)} />
          </span>
          <span className="inv-card__bottom">
            <span className="inv-card__due">
              <Icon name="calendar" />
              Határidő: <span className="num">{date(inv?.due_date)}</span>
            </span>
            <span className="amount-huf num">{huf(d)}</span>
          </span>
          <Icon name="chevron-down" className="inv-card__chevron" />
        </summary>
        <div className="inv-card__more">
          <KeyValues
            compact
            pairs={[
              ["Bruttó (eredeti)", gross(d)],
              ["MNB-árfolyam", rate(d)],
              ["Árf. dátuma", date(inv?.fx_date)],
              ["Teljesítés", date(inv?.fulfillment_date)],
              ["Kiállítás", date(inv?.issue_date)],
              ["Forrásfájl", <PdfLink d={d} />],
            ]}
          />
          {d.issues.length > 0 && (
            <p className="note">
              <Icon name="triangle-alert" />
              {d.issues.map((i) => i.message).join(" | ")}
            </p>
          )}
          <button type="button" className="btn btn--ghost btn--block" onClick={() => onOpen(d.id)}>
            Minden adat megtekintése
          </button>
        </div>
      </details>
    </li>
  );
}

function HeaderCells({ view, onSort }: { view: InvoiceView; onSort(key: string): void }) {
  return COLUMNS.map((c) => {
    const active = view.sort === c.key;
    const ascending = view.order === "asc";
    const icon = active ? (ascending ? "arrow-up" : "arrow-down") : "chevrons-up-down";
    return (
      <th
        key={c.key}
        scope="col"
        className={["sortable", c.num ? "num-col" : "", c.className ?? ""].filter(Boolean).join(" ")}
        aria-sort={active ? (ascending ? "ascending" : "descending") : "none"}
      >
        <button type="button" onClick={() => onSort(c.key)}>
          {c.label}
          <Icon name={icon} />
        </button>
      </th>
    );
  });
}

function Pager({ page, pages, onPage }: { page: number; pages: number; onPage(p: number): void }) {
  if (pages <= 1) return null;
  return (
    <nav className="pager" aria-label="Lapozás">
      <button
        type="button"
        className="pager__btn"
        disabled={page === 1}
        aria-label="Előző oldal"
        onClick={() => onPage(page - 1)}
      >
        <Icon name="chevron-left" />
      </button>
      {pagerItems(page, pages).map((n, i) =>
        n === null ? (
          <span key={`gap-${i}`} className="pager__gap">
            …
          </span>
        ) : (
          <button
            key={n}
            type="button"
            className="pager__btn"
            aria-label={`${n}. oldal`}
            aria-current={n === page ? "page" : undefined}
            onClick={() => onPage(n)}
          >
            {n}
          </button>
        ),
      )}
      <button
        type="button"
        className="pager__btn"
        disabled={page === pages}
        aria-label="Következő oldal"
        onClick={() => onPage(page + 1)}
      >
        <Icon name="chevron-right" />
      </button>
    </nav>
  );
}

interface SelectProps {
  label: string;
  all: string;
  options: [string, string][];
  value: string;
  onChange(value: string): void;
}

function FilterSelect({ label, all, options, value, onChange }: SelectProps) {
  return (
    <label className="field field--select">
      <span className="visually-hidden">{label}</span>
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">{all}</option>
        {options.map(([v, text]) => (
          <option key={v} value={v}>
            {text}
          </option>
        ))}
      </select>
    </label>
  );
}

const same = (values: string[]): [string, string][] => values.map((v) => [v, v]);

const DIRECTIONS: [InvoiceView["dir"], string][] = [
  ["", "Mind"],
  ["outgoing", "Kimenő"],
  ["incoming", "Bejövő"],
];

interface Props {
  documents: DocumentRow[];
  loading: boolean;
  onOpen(id: number): void;
}

/** c) Invoice list: search and filters, sortable table (cards on phones), pager. */
export default function InvoiceList({ documents, loading, onOpen }: Props) {
  const [rawView, setRawView] = useState<InvoiceView>(DEFAULT_VIEW);
  const [search, setSearch] = useState("");
  const cards = useMediaQuery(CARDS_LAYOUT_QUERY);
  const sectionRef = useRef<HTMLElement>(null);

  const opts = useMemo(() => filterOptions(documents), [documents]);
  const view = useMemo(() => sanitizeView(rawView, opts), [rawView, opts]);
  const rows = useMemo(() => filterAndSort(documents, view), [documents, view]);
  const page = paginate(rows, view.page);

  const setView = (patch: Partial<InvoiceView>) => setRawView((v) => ({ ...v, ...patch, page: 1 }));

  useEffect(() => {
    const t = window.setTimeout(
      () => setRawView((v) => (v.q === search ? v : { ...v, q: search, page: 1 })),
      150,
    );
    return () => window.clearTimeout(t);
  }, [search]);

  const onSort = (key: string) =>
    setView({ sort: key, order: view.sort === key && view.order === "asc" ? "desc" : "asc" });
  const onPage = (p: number) => {
    setRawView((v) => ({ ...v, page: p }));
    sectionRef.current?.scrollIntoView({ behavior: scrollBehavior, block: "start" });
  };
  const resetFilters = () => {
    setSearch("");
    setRawView((v) => ({ ...DEFAULT_VIEW, sort: v.sort, order: v.order }));
  };

  const sortKey = `${view.sort}:${view.order}`;
  const customSort = !SORT_OPTIONS.some(([key]) => key === sortKey);

  const noMatch = (
    <EmptyState icon="search" title="Nincs a szűrésnek megfelelő számla">
      <button type="button" className="btn btn--ghost btn--sm" onClick={resetFilters}>
        Szűrők törlése
      </button>
    </EmptyState>
  );

  let body;
  if (loading) {
    body = <Skeleton />;
  } else if (!documents.length) {
    body = (
      <div className="card__body">
        <EmptyState
          icon="receipt"
          title="Még nincs feltöltött számla"
          text="A számlák a kinyert mezőkkel, az MNB-árfolyammal és a forintösszeggel itt jelennek meg."
        />
      </div>
    );
  } else {
    const range = rows.length ? `${page.start + 1}–${page.start + page.rows.length}` : "0";
    const of =
      rows.length === documents.length
        ? `${documents.length} dokumentum`
        : `${rows.length} találat (összesen ${documents.length} dokumentum)`;
    body = (
      <>
        {!page.rows.length ? (
          noMatch
        ) : cards ? (
          <ul className="inv-cards">
            {page.rows.map((d) => (
              <Card key={d.id} d={d} onOpen={onOpen} />
            ))}
          </ul>
        ) : (
          <div className="table-scroll">
            <table className="table inv-table">
              <caption className="visually-hidden">Feltöltött számlák</caption>
              <thead>
                <tr>
                  <HeaderCells view={view} onSort={onSort} />
                </tr>
              </thead>
              <tbody>
                {page.rows.map((d) => (
                  <Row key={d.id} d={d} onOpen={onOpen} />
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="table-footer">
          <span className="num" aria-live="polite">
            {range} / {of}
          </span>
          <Pager page={page.page} pages={page.pages} onPage={onPage} />
        </div>
      </>
    );
  }

  return (
    <section id="szamlak" className="section" aria-labelledby="szamlak-title" ref={sectionRef}>
      <div className="card">
        <div className="card__header card__header--wrap">
          <div>
            <h2 className="card__title" id="szamlak-title">
              <Icon name="receipt" />
              Számlalista
            </h2>
            <p className="card__subtitle">
              Kinyert mezők, eredeti összeg, MNB-árfolyam és forintösszeg. Válassz egy számlát a részletekért.
            </p>
          </div>
        </div>
        <div className="toolbar" role="search" aria-label="Számlák szűrése">
          <label className="field field--search">
            <span className="visually-hidden">Keresés</span>
            <Icon name="search" />
            <input
              type="search"
              placeholder="Számlaszám, partner, adószám…"
              autoComplete="off"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </label>
          <div className="segmented segmented--dir" role="group" aria-label="Irány">
            {DIRECTIONS.map(([dir, label]) => (
              <button
                key={dir || "all"}
                type="button"
                className={`segmented__btn${view.dir === dir ? " is-active" : ""}`}
                aria-pressed={view.dir === dir}
                onClick={() => setView({ dir })}
              >
                {label}
              </button>
            ))}
          </div>
          <FilterSelect
            label="Állapot"
            all="Minden állapot"
            options={opts.statuses.map((s) => [s, STATUS_LABELS[s]])}
            value={view.status}
            onChange={(status) => setView({ status: status as InvoiceView["status"] })}
          />
          <FilterSelect
            label="Partner"
            all="Minden partner"
            options={same(opts.partners)}
            value={view.partner}
            onChange={(partner) => setView({ partner })}
          />
          <FilterSelect
            label="Pénznem"
            all="Minden pénznem"
            options={same(opts.currencies)}
            value={view.currency}
            onChange={(currency) => setView({ currency })}
          />
          <FilterSelect
            label="Fizetési határidő hónapja"
            all="Minden határidő-hónap"
            options={same(opts.months)}
            value={view.month}
            onChange={(month) => setView({ month })}
          />
          <label className="field field--select mobile-sort">
            <span className="visually-hidden">Rendezés</span>
            <select
              value={sortKey}
              onChange={(e) => {
                const [sort = "due", order] = e.target.value.split(":");
                setView({ sort, order: order === "desc" ? "desc" : "asc" });
              }}
            >
              {SORT_OPTIONS.map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
              {customSort && <option value={sortKey}>Egyéni (táblázat fejléce)</option>}
            </select>
          </label>
        </div>
        {body}
      </div>
    </section>
  );
}

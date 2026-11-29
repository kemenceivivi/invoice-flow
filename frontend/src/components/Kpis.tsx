import type { Report } from "../api";
import { reportTotals, type DocCounts } from "../documentStats";
import { formatHuf, formatSigned, hufNumber } from "../format";
import { Icon } from "./Icon";

interface KpiProps {
  tone: string;
  icon: string;
  title: string;
  value: string | null;
  sub: string;
  valueClass?: string;
}

function Kpi({ tone, icon, title, value, sub, valueClass = "" }: KpiProps) {
  return (
    <article className={`kpi kpi--${tone}`}>
      <div className="kpi__head">
        <span className="kpi__icon">
          <Icon name={icon} />
        </span>
        {title}
      </div>
      <div className={`kpi__value ${value === null ? "skeleton" : valueClass}`.trim()}>{value ?? "–"}</div>
      <div className="kpi__sub">{sub}</div>
    </article>
  );
}

/** Totals of the completed invoices. */
export default function Kpis({ report, counts }: { report: Report | null; counts: DocCounts }) {
  const totals = report && reportTotals(report);
  const balance = totals ? totals.outgoing - totals.incoming : 0;
  return (
    <section id="attekintes" className="section" aria-labelledby="attekintes-title">
      <h2 id="attekintes-title" className="visually-hidden">
        Áttekintés
      </h2>
      <div className="kpis" aria-busy={!report}>
        <Kpi
          tone="out"
          icon="arrow-up-right"
          title="Várható bevétel"
          sub="Kész kimenő számlák alapján"
          value={totals && formatHuf(totals.outgoing)}
        />
        <Kpi
          tone="in"
          icon="arrow-down-left"
          title="Várható kiadás"
          sub="Kész bejövő számlák alapján"
          value={totals && formatHuf(totals.incoming)}
        />
        <Kpi
          tone="balance"
          icon="scale"
          title="Várható egyenleg"
          sub="Várható bevétel − várható kiadás"
          value={totals && formatSigned(balance)}
          valueClass={balance > 0 ? "is-positive" : balance < 0 ? "is-negative" : ""}
        />
        <Kpi
          tone="count"
          icon="files"
          title="Feldolgozott számla"
          sub={report ? `${report.partners.length} partner` : ""}
          value={report && hufNumber.format(counts.completed)}
        />
      </div>
    </section>
  );
}

interface AlertProps {
  report: Report | null;
  fxBusy: boolean;
  onRetryFx(): void;
  onShowProblems(): void;
}

/** What is missing from the report, so that it never looks complete when it is not. */
export function ReportAlerts({ report, fxBusy, onRetryFx, onShowProblems }: AlertProps) {
  if (!report) return null;
  const { review, waiting_fx, error } = report.excluded;
  const parts = [
    review ? `${review} ellenőrzendő` : null,
    waiting_fx ? `${waiting_fx} árfolyamra vár` : null,
    error ? `${error} hibás` : null,
  ].filter(Boolean);
  if (!parts.length) return null;
  return (
    <div className="callout callout--warning section">
      <Icon name="triangle-alert" />
      <div>
        <strong>A kimutatásból kimaradt: {parts.join(", ")}.</strong> Az összegek ezek nélkül értendők.
        <div className="chips">
          <button type="button" className="btn btn--ghost btn--sm" onClick={onShowProblems}>
            Megnyitás a naplóban
          </button>
          {waiting_fx > 0 && (
            <button type="button" className="btn btn--ghost btn--sm" disabled={fxBusy} onClick={onRetryFx}>
              <Icon name="refresh-cw" />
              Árfolyam újrapróbálása
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

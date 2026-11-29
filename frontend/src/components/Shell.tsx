import { useEffect, useRef, type MouseEvent } from "react";
import { hufNumber } from "../format";
import { useScrollSpy } from "../hooks/useScrollSpy";
import type { DocCounts } from "../documentStats";
import { Icon } from "./Icon";

/** Report sections: anchor, icon, label, short label for the mobile nav. */
const NAV = [
  { id: "attekintes", icon: "layout-dashboard", label: "Áttekintés", short: "Áttekintés" },
  { id: "cashflow", icon: "chart-line", label: "Cash-flow", short: "Cash-flow" },
  { id: "partnerek", icon: "building-2", label: "Partnerek", short: "Partnerek" },
  { id: "szamlak", icon: "receipt", label: "Számlák", short: "Számlák" },
  { id: "naplo", icon: "list-checks", label: "Feldolgozási napló", short: "Napló" },
] as const;
const NAV_IDS = NAV.map((n) => n.id);

type Tone = "busy" | "idle" | "error" | "warn" | "ok";
interface DatasetStatus {
  tone: Tone;
  icon: string;
  text: string;
}

function datasetStatus(counts: DocCounts, uploadsInFlight: number): DatasetStatus {
  if (counts.pending || uploadsInFlight) {
    const done = counts.total - counts.pending;
    return {
      tone: "busy",
      icon: "loader-circle",
      text: uploadsInFlight ? `Feltöltés: ${uploadsInFlight} fájl` : `Feldolgozás: ${done} / ${counts.total}`,
    };
  }
  if (!counts.total) return { tone: "idle", icon: "inbox", text: "Nincs feltöltött fájl" };
  if (counts.error) return { tone: "error", icon: "triangle-alert", text: `${counts.error} hibás fájl` };
  const waiting = counts.review + counts.waitingFx;
  if (waiting) return { tone: "warn", icon: "triangle-alert", text: `${waiting} tétel teendővel` };
  return { tone: "ok", icon: "circle-check", text: "Minden fájl feldolgozva" };
}

export interface ShellProps {
  counts: DocCounts | null;
  invoiceCount: number;
  uploadsInFlight: number;
  onUpload: () => void;
  onReset: () => void;
  onShowProblems: () => void;
}

function ErrorBadge({ errors }: { errors: number }) {
  if (!errors) return null;
  return (
    <span className="nav__badge" aria-label={`${errors} hibás fájl`}>
      {errors}
    </span>
  );
}

const resetDisabled = (counts: DocCounts | null, inFlight: number): boolean => !counts || (!counts.total && !inFlight);

export function Sidebar({ counts, invoiceCount, uploadsInFlight, onUpload, onReset, onShowProblems }: ShellProps) {
  const active = useScrollSpy(NAV_IDS);
  const st = counts ? datasetStatus(counts, uploadsInFlight) : null;
  const disabled = resetDisabled(counts, uploadsInFlight);
  const finished = counts ? counts.total - counts.pending : 0;
  const showProblems = (ev: MouseEvent): void => {
    ev.preventDefault();
    onShowProblems();
  };

  return (
    <aside className="sidebar" id="sidebar" aria-label="Oldalsáv">
      <div className="brand">
        <span className="brand__mark">
          <Icon name="receipt" />
        </span>
        <div>
          <div className="brand__name">InvoiceFlow</div>
          <div className="brand__sub">Cash-flow · HUF</div>
        </div>
      </div>

      <button type="button" className="btn btn--primary btn--lg btn--block" onClick={onUpload} aria-haspopup="dialog">
        <Icon name="upload" />
        Számlák feltöltése
      </button>

      <nav className="nav" aria-label="Kimutatás szakaszai">
        {NAV.map((n) => (
          <a
            key={n.id}
            className={`nav__link${active === n.id ? " is-active" : ""}`}
            href={`#${n.id}`}
            aria-current={active === n.id ? "location" : undefined}
          >
            <Icon name={n.icon} />
            {n.label}
            {n.id === "naplo" && <ErrorBadge errors={counts?.error ?? 0} />}
          </a>
        ))}
      </nav>

      <div className="sidebar__footer">
        <section className="dataset" aria-labelledby="dataset-title">
          <h2 className="dataset__title" id="dataset-title">
            Aktuális adatkészlet
          </h2>
          <div className="dataset__body" aria-live="polite">
            {!counts || !st ? (
              <div className="skeleton skeleton--line" />
            ) : (
              <>
                <dl className="dataset__stats">
                  <div>
                    <dt>Számla</dt>
                    <dd className="num">{hufNumber.format(invoiceCount)}</dd>
                  </div>
                  <div>
                    <dt>Fájl</dt>
                    <dd className="num">{hufNumber.format(counts.total)}</dd>
                  </div>
                </dl>
                {st.tone === "error" || st.tone === "warn" ? (
                  <a className={`dataset__status is-${st.tone}`} href="#naplo" onClick={showProblems}>
                    <Icon name={st.icon} />
                    {st.text}
                  </a>
                ) : (
                  <p className={`dataset__status is-${st.tone}`}>
                    <Icon name={st.icon} className={st.tone === "busy" ? "spin" : ""} />
                    {st.text}
                  </p>
                )}
                {counts.pending > 0 && counts.total > 0 && (
                  <div
                    className="progress progress--dark"
                    role="progressbar"
                    aria-label="Feldolgozott fájlok"
                    aria-valuemin={0}
                    aria-valuemax={counts.total}
                    aria-valuenow={finished}
                  >
                    <div className="progress__bar is-active" style={{ width: `${(100 * finished) / counts.total}%` }} />
                  </div>
                )}
              </>
            )}
          </div>
          <button
            type="button"
            className="btn btn--sidebar-danger btn--block"
            onClick={onReset}
            aria-haspopup="dialog"
            disabled={disabled}
            title={disabled ? "Nincs törölhető adat" : ""}
          >
            <Icon name="trash-2" />
            Adatok törlése
          </button>
        </section>
      </div>
    </aside>
  );
}

/** Mobile / tablet: compact, horizontally scrolling section navigation. */
export function Topbar({ errors }: { errors: number }) {
  const active = useScrollSpy(NAV_IDS);
  const navRef = useRef<HTMLElement>(null);

  useEffect(() => {
    // keep the active chip visible in the horizontally scrolling nav (no vertical scroll)
    const nav = navRef.current;
    const a = nav?.querySelector<HTMLAnchorElement>(`[href="#${active}"]`);
    if (!nav || !a || !nav.offsetParent) return;
    const left = a.offsetLeft - 12;
    const right = a.offsetLeft + a.offsetWidth + 12;
    if (left < nav.scrollLeft) nav.scrollLeft = left;
    else if (right > nav.scrollLeft + nav.clientWidth) nav.scrollLeft = right - nav.clientWidth;
  }, [active]);

  return (
    <header className="topbar">
      <span className="brand__mark brand__mark--sm" aria-hidden="true">
        <Icon name="receipt" />
      </span>
      <nav className="topnav" aria-label="Kimutatás szakaszai" ref={navRef}>
        {NAV.map((n) => (
          <a
            key={n.id}
            className={`topnav__link${active === n.id ? " is-active" : ""}`}
            href={`#${n.id}`}
            aria-current={active === n.id ? "location" : undefined}
          >
            {n.short}
            {n.id === "naplo" && <ErrorBadge errors={errors} />}
          </a>
        ))}
      </nav>
    </header>
  );
}

/** Mobile / tablet: fixed bottom action bar. */
export function ActionBar({ counts, invoiceCount, uploadsInFlight, onUpload, onReset }: ShellProps) {
  const st = counts ? datasetStatus(counts, uploadsInFlight) : null;
  const disabled = resetDisabled(counts, uploadsInFlight);
  return (
    <div className="action-bar" role="region" aria-label="Adatkészlet műveletei">
      <p className="action-bar__status" aria-live="polite" data-tone={st?.tone}>
        {st ? (
          <>
            <Icon name={st.icon} className={st.tone === "busy" ? "spin" : ""} />
            <span>
              {hufNumber.format(invoiceCount)} számla · {st.text}
            </span>
          </>
        ) : (
          " "
        )}
      </p>
      <div className="action-bar__buttons">
        <button type="button" className="btn btn--primary" onClick={onUpload} aria-haspopup="dialog">
          <Icon name="upload" />
          Feltöltés
        </button>
        <button
          type="button"
          className="btn btn--danger-outline"
          onClick={onReset}
          aria-haspopup="dialog"
          disabled={disabled}
          title={disabled ? "Nincs törölhető adat" : ""}
        >
          <Icon name="trash-2" />
          Törlés
        </button>
      </div>
    </div>
  );
}

export function PageFooter() {
  return (
    <footer className="page-footer">
      <p>
        <Icon name="landmark" />
        <span>
          Árfolyamforrás: Magyar Nemzeti Bank (a teljesítés napján, illetve az azt megelőző utolsó jegyzési napon
          érvényes árfolyam). Minden összeg bruttó, számlánként egész forintra kerekítve.
        </span>
      </p>
    </footer>
  );
}

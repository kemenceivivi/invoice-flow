import { useState } from "react";
import type { DocumentRow, Report } from "../api";
import { partnerMeta, reportTotals } from "../documentStats";
import { hufNumber } from "../format";
import { Icon } from "./Icon";
import { EmptyState, Skeleton } from "./ui";

interface Props {
  report: Report | null;
  documents: DocumentRow[];
}

function Table({ report, documents }: { report: Report; documents: DocumentRow[] }) {
  const [scrolled, setScrolled] = useState(false);
  const meta = partnerMeta(documents, report.partners);
  const totals = reportTotals(report);
  const row = (key: "incoming" | "outgoing") => (
    <tr>
      <th scope="row" className={`sticky-col row-label row-label--${key === "incoming" ? "in" : "out"}`}>
        <Icon name={key === "incoming" ? "arrow-down-left" : "arrow-up-right"} />
        {key === "incoming" ? "Össz bejövő" : "Össz kimenő"}
      </th>
      {report.partners.map((p) => (
        <td key={p.id} className={`num-col num${p[key] ? "" : " is-zero"}`}>
          {hufNumber.format(p[key])}
        </td>
      ))}
      <td className="num-col num total-col">{hufNumber.format(totals[key])}</td>
    </tr>
  );
  return (
    <div
      className={`table-scroll partner-scroll${scrolled ? " is-scrolled" : ""}`}
      tabIndex={0}
      aria-label="Cégenkénti összesítő"
      onScroll={(e) => setScrolled(e.currentTarget.scrollLeft > 0)}
    >
      <table className="table partner-table">
        <caption className="visually-hidden">
          Partnerenkénti bruttó bejövő és kimenő összeg forintban
        </caption>
        <thead>
          <tr>
            <th scope="col" className="sticky-col">
              <span className="visually-hidden">Irány</span>
            </th>
            {report.partners.map((p) => (
              <th key={p.id} scope="col" className="num-col" title={p.name_variants.join("\n")}>
                <span className="partner-name">{p.name}</span>
                <span className="partner-meta">
                  {meta.get(p.id)?.taxId ?? "adószám nélkül"} · {meta.get(p.id)?.invoices ?? 0} számla
                </span>
              </th>
            ))}
            <th scope="col" className="num-col total-col">
              Összesen
            </th>
          </tr>
        </thead>
        <tbody>
          {row("incoming")}
          {row("outgoing")}
        </tbody>
      </table>
    </div>
  );
}

/** b) One column per partner company, gross incoming / outgoing in HUF. */
export default function PartnerTable({ report, documents }: Props) {
  const count = report?.partners.length ?? 0;
  return (
    <section id="partnerek" className="section" aria-labelledby="partnerek-title">
      <div className="card">
        <div className="card__header">
          <div>
            <h2 className="card__title" id="partnerek-title">
              <Icon name="building-2" />
              Cégenkénti összesítő
            </h2>
            <p className="card__subtitle">Bruttó, HUF · partnerek adószám szerint összevonva</p>
          </div>
          <span className="muted nowrap">{count ? `${count} partner` : ""}</span>
        </div>
        {!report ? (
          <Skeleton />
        ) : count ? (
          <Table report={report} documents={documents} />
        ) : (
          <div className="card__body">
            <EmptyState
              icon="building-2"
              title="Még nincs partner"
              text="A partnerek a számlák feldolgozása után jelennek meg, adószám szerint összevonva."
            />
          </div>
        )}
      </div>
    </section>
  );
}

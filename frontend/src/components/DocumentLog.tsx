import type { DocumentRow } from "../api";
import { isProblem } from "../documentStats";
import { Icon } from "./Icon";
import { EmptyState, Skeleton, StatusBadge } from "./ui";

export type LogFilter = "all" | "problem";

const FILTERS: [LogFilter, string][] = [
  ["all", "Mind"],
  ["problem", "Teendővel"],
];

interface Props {
  documents: DocumentRow[];
  loading: boolean;
  open: boolean;
  onOpenChange(open: boolean): void;
  filter: LogFilter;
  onFilter(f: LogFilter): void;
  retrying: ReadonlySet<number>;
  onRetry(id: number): void;
  onOpen(id: number): void;
}

/** Per-file processing log. */
export default function DocumentLog(props: Props) {
  const { documents, loading, open, onOpenChange, filter, onFilter, retrying, onRetry, onOpen } = props;
  const problems = documents.filter(isProblem);
  const shown = filter === "all" ? documents : problems;

  let content;
  if (loading) {
    content = <Skeleton />;
  } else if (!documents.length) {
    content = (
      <div className="card__body">
        <EmptyState
          icon="list-checks"
          title="A napló üres"
          text="A feltöltött fájlok fájlonkénti állapota itt jelenik meg."
        />
      </div>
    );
  } else {
    content = (
      <details
        className="disclosure log-details"
        id="naplo-log"
        open={open}
        onToggle={(e) => onOpenChange(e.currentTarget.open)}
      >
        <summary className="disclosure__summary">
          <Icon name="chevron-right" className="disclosure__chevron" />
          <span>Fájlonkénti napló</span>
          <span className="muted num">
            {documents.length} fájl{problems.length ? ` · ${problems.length} teendővel` : ""}
          </span>
        </summary>
        <div className="log-toolbar">
          <div className="segmented" role="group" aria-label="Napló szűrése">
            {FILTERS.map(([f, label]) => (
              <button
                key={f}
                type="button"
                className={`segmented__btn${filter === f ? " is-active" : ""}`}
                aria-pressed={filter === f}
                onClick={() => onFilter(f)}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
        <div className="table-scroll table-scroll--tall" tabIndex={0} aria-label="Fájlonkénti napló">
          <table className="table log-table">
            <thead>
              <tr>
                <th scope="col">Fájl</th>
                <th scope="col">Állapot</th>
                <th scope="col">Számlaszám</th>
                <th scope="col">Megjegyzés</th>
                <th scope="col">
                  <span className="visually-hidden">Művelet</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {shown.map((d) => (
                <tr key={d.id}>
                  <td className="cell-file" title={d.filename}>
                    <Icon name="file-text" className="muted" />
                    <button type="button" className="link-inline truncate" onClick={() => onOpen(d.id)}>
                      {d.filename}
                    </button>
                  </td>
                  <td className="nowrap">
                    <StatusBadge status={d.status} />
                    {d.extraction_method === "llm" && (
                      <span className="badge badge--accent" title="LLM-tartalékkal kinyerve">
                        <Icon name="sparkles" />
                        LLM
                      </span>
                    )}
                  </td>
                  <td className="nowrap num">{d.invoice?.invoice_number ?? "–"}</td>
                  <td className="cell-msg">
                    {d.issues.length ? (
                      d.issues.map((i, n) => (
                        <div
                          key={`${i.code}-${n}`}
                          className={d.status === "error" ? "text-danger" : "text-warning"}
                        >
                          {i.message}
                        </div>
                      ))
                    ) : (
                      <span className="muted">–</span>
                    )}
                  </td>
                  <td className="cell-action">
                    {d.status === "error" && d.retryable && (
                      <button
                        type="button"
                        className="btn btn--ghost btn--sm retry-btn"
                        disabled={retrying.has(d.id)}
                        aria-label={`${d.filename} újrafeldolgozása`}
                        onClick={() => onRetry(d.id)}
                      >
                        <Icon name="refresh-cw" />
                        Újra
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!shown.length && <p className="filter-empty">Nincs teendővel járó fájl.</p>}
      </details>
    );
  }

  return (
    <section id="naplo" className="section" aria-labelledby="naplo-title">
      <div className="card">
        <div className="card__header">
          <div>
            <h2 className="card__title" id="naplo-title">
              <Icon name="list-checks" />
              Feldolgozási napló
            </h2>
            <p className="card__subtitle">Fájlonkénti állapot, hibák és figyelmeztetések</p>
          </div>
        </div>
        {content}
      </div>
    </section>
  );
}

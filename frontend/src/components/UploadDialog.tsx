import { useMemo, useRef, useState, type DragEvent } from "react";
import { uploadFiles, type DocumentRow, type Settings, type UploadResponse } from "../api";
import { countDocuments } from "../documentStats";
import { Icon } from "./Icon";
import { Modal } from "./Modal";

interface Props {
  open: boolean;
  onClose(): void;
  documents: DocumentRow[];
  settings: Settings | null;
  /** Number of files being sent right now. */
  onInFlight(files: number): void;
  onUploaded(): Promise<void>;
}

interface Stat {
  label: string;
  value: number;
  tone: "success" | "warning" | "neutral" | "danger";
  icon: string;
}

function batchStats(batch: UploadResponse, documents: DocumentRow[]): Stat[] {
  const ids = new Set(batch.files.map((f) => f.document_id).filter((id) => id !== null));
  const c = countDocuments(documents.filter((d) => ids.has(d.id)));
  const outcome = (o: string) => batch.files.filter((f) => f.outcome === o).length;
  return [
    { label: "Új", value: outcome("accepted") + outcome("requeued"), tone: "neutral", icon: "upload" },
    { label: "Már feltöltve", value: outcome("already_uploaded"), tone: "neutral", icon: "copy" },
    { label: "Feldolgozás alatt", value: c.pending, tone: "neutral", icon: "loader-circle" },
    { label: "Kész", value: c.completed, tone: "success", icon: "circle-check" },
    { label: "Ellenőrzendő", value: c.review, tone: "warning", icon: "triangle-alert" },
    { label: "Árfolyamra vár", value: c.waitingFx, tone: "warning", icon: "landmark" },
    { label: "Duplikátum", value: c.duplicate, tone: "neutral", icon: "copy" },
    { label: "Hibás", value: c.error + outcome("rejected"), tone: "danger", icon: "circle-x" },
  ];
}

/** Upload: modal on desktop, full-screen sheet on phones. The whole selection goes in one request. */
export default function UploadDialog({ open, onClose, documents, settings, onInFlight, onUploaded }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [batch, setBatch] = useState<UploadResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);

  const stats = useMemo(() => (batch ? batchStats(batch, documents) : []), [batch, documents]);
  const rejected = batch?.files.filter((f) => f.outcome === "rejected") ?? [];
  const pending = stats.find((s) => s.label === "Feldolgozás alatt")?.value ?? 0;

  async function send(files: File[]) {
    if (files.length === 0 || busy) return;
    setBusy(true);
    setError(null);
    onInFlight(files.length);
    try {
      setBatch(await uploadFiles(files));
      await onUploaded();
    } catch (e) {
      setError(e instanceof Error ? e.message : "A feltöltés nem sikerült.");
    } finally {
      setBusy(false);
      onInFlight(0);
      if (input.current) input.current.value = "";
    }
  }

  function onDrop(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault();
    setDragging(false);
    void send(Array.from(event.dataTransfer.files));
  }

  const dropClass = `dropzone${dragging ? " is-dragging" : ""}${busy ? " is-busy" : ""}`;

  return (
    <Modal open={open} onClose={onClose} className="modal modal--sheet modal--upload" labelledBy="upload-title">
      <div className="modal__header">
        <h2 className="modal__title" id="upload-title">
          <Icon name="cloud-upload" />
          Számlák feltöltése
        </h2>
        <button type="button" className="icon-btn" data-close aria-label="Bezárás">
          <Icon name="x" />
        </button>
      </div>
      <div className="modal__body modal__body--scroll">
        <label
          className={dropClass}
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
        >
          <span className="drop-label__icon">
            <Icon name={busy ? "loader-circle" : "cloud-upload"} className={busy ? "spin" : ""} />
          </span>
          <span className="drop-label__title">
            {busy ? (
              "Feltöltés…"
            ) : (
              <>
                Húzd ide a PDF-számlákat, vagy <span className="drop-label__action">tallózz</span>
              </>
            )}
          </span>
          <span className="drop-label__text">Csak PDF · egyszerre több fájl is</span>
          <input
            ref={input}
            type="file"
            className="visually-hidden"
            multiple
            accept="application/pdf"
            disabled={busy}
            onChange={(e) => void send(Array.from(e.target.files ?? []))}
          />
        </label>
        {settings && !settings.llm_enabled && (
          <p className="note note--info" style={{ marginTop: 0 }}>
            <Icon name="info" />
            Az LLM-tartalék ki van kapcsolva (nincs OPENROUTER_API_KEY): a bizonytalan számlák ellenőrzendők
            lesznek.
          </p>
        )}
        {error && (
          <p className="form-error" role="alert">
            {error}
          </p>
        )}
        {batch && (
          <section className="upload-status" aria-labelledby="upload-status-title">
            <h3 className="section-label" id="upload-status-title">
              Utolsó feltöltés: {batch.files.length} fájl
            </h3>
            <div aria-live="polite">
              <dl className="stat-grid" style={{ marginTop: 0 }}>
                {stats
                  .filter((s) => s.value > 0)
                  .map((s) => (
                    <div key={s.label} className={`stat stat--${s.tone}`}>
                      <dt>
                        <Icon name={s.icon} className={s.icon === "loader-circle" ? "spin" : ""} />
                        {s.label}
                      </dt>
                      <dd className="num">{s.value}</dd>
                    </div>
                  ))}
              </dl>
              {pending > 0 && (
                <p className="note note--info">
                  <Icon name="info" />
                  Az ablak bezárható, a feldolgozás a háttérben folytatódik.
                </p>
              )}
            </div>
            {rejected.length > 0 && (
              <ul className="reject-list">
                {rejected.map((f, i) => (
                  <li key={`${f.filename}-${i}`}>
                    {f.filename}: {f.error?.message ?? "elutasítva"}
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}
      </div>
      <div className="modal__footer">
        <button type="button" className="btn btn--primary" data-close>
          Kész
        </button>
      </div>
    </Modal>
  );
}

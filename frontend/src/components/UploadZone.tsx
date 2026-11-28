import { useMemo, useRef, useState, type DragEvent } from "react";
import { uploadFiles, type DocumentRow, type Settings, type UploadResponse } from "../api";

interface Props {
  documents: DocumentRow[];
  settings: Settings | null;
  onUploaded(): Promise<void>;
}

interface BatchCounts {
  label: string;
  value: number;
}

function batchCounts(batch: UploadResponse, documents: DocumentRow[]): BatchCounts[] {
  const ids = new Set(batch.files.map((f) => f.document_id).filter((id) => id !== null));
  const docs = documents.filter((d) => ids.has(d.id));
  const count = (pred: (d: DocumentRow) => boolean) => docs.filter(pred).length;
  const outcome = (o: string) => batch.files.filter((f) => f.outcome === o).length;
  return [
    { label: "új", value: outcome("accepted") + outcome("requeued") },
    { label: "már feltöltve", value: outcome("already_uploaded") },
    { label: "elutasítva", value: outcome("rejected") },
    {
      label: "feldolgozás alatt",
      value: count((d) => d.status === "queued" || d.status === "processing"),
    },
    { label: "ellenőrzendő", value: count((d) => d.status === "review") },
    { label: "árfolyamra vár", value: count((d) => d.status === "waiting_fx") },
    { label: "kész", value: count((d) => d.status === "completed") },
    { label: "duplikátum", value: count((d) => d.status === "duplicate") },
    { label: "hibás", value: count((d) => d.status === "error") },
  ];
}

export default function UploadZone({ documents, settings, onUploaded }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [batch, setBatch] = useState<UploadResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);

  const counts = useMemo(() => (batch ? batchCounts(batch, documents) : []), [batch, documents]);
  const rejected = batch?.files.filter((f) => f.outcome === "rejected") ?? [];

  async function send(files: File[]) {
    if (files.length === 0) return;
    setBusy(true);
    setError(null);
    try {
      setBatch(await uploadFiles(files));
      await onUploaded();
    } catch (e) {
      setError(e instanceof Error ? e.message : "A feltöltés nem sikerült.");
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  }

  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
    void send(Array.from(event.dataTransfer.files));
  }

  return (
    <section className="card">
      <h2>Feltöltés</h2>
      <div
        className={`dropzone${dragging ? " dragging" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
      >
        <p>Húzd ide a PDF-számlákat, vagy</p>
        <label className="button">
          {busy ? "Feltöltés…" : "Fájlok kiválasztása"}
          <input
            ref={input}
            type="file"
            multiple
            accept="application/pdf"
            hidden
            disabled={busy}
            onChange={(e) => void send(Array.from(e.target.files ?? []))}
          />
        </label>
      </div>
      {settings && !settings.llm_enabled && (
        <p className="note">
          Az LLM-tartalék ki van kapcsolva (nincs OPENROUTER_API_KEY): a bizonytalan számlák
          ellenőrzendők lesznek.
        </p>
      )}
      {error && <p className="error">{error}</p>}
      {batch && (
        <div className="batch">
          <p>Utolsó feltöltés: {batch.files.length} fájl</p>
          <ul className="counts">
            {counts
              .filter((c) => c.value > 0)
              .map((c) => (
                <li key={c.label}>
                  <strong>{c.value}</strong> {c.label}
                </li>
              ))}
          </ul>
          {rejected.length > 0 && (
            <ul className="rejected">
              {rejected.map((f, i) => (
                <li key={`${f.filename}-${i}`}>
                  {f.filename}: {f.error?.message ?? "elutasítva"}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}

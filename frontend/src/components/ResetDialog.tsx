import { useState } from "react";
import { deleteAll } from "../api";
import { hufNumber } from "../format";
import type { DocCounts } from "../documentStats";
import { Icon } from "./Icon";
import { Modal } from "./Modal";

interface ResetDialogProps {
  open: boolean;
  onClose: () => void;
  counts: DocCounts | null;
  invoiceCount: number;
  uploadsInFlight: number;
  /** Called after the server has deleted the data. */
  onDeleted: () => void;
}

function blocker(counts: DocCounts | null, uploadsInFlight: number): string {
  if (uploadsInFlight) return `${uploadsInFlight} fájl feltöltése még folyamatban van. A törlés a feltöltés végén lesz elérhető.`;
  if (counts?.pending)
    return `${counts.pending} fájl feldolgozása még folyamatban van. A törlés a feldolgozás végén lesz elérhető – az ablak nyitva hagyható.`;
  return "";
}

/** Dataset reset confirmation. Deletes documents and invoices; the MNB rate cache is kept. */
export function ResetDialog({ open, onClose, counts, invoiceCount, uploadsInFlight, onDeleted }: ResetDialogProps) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const block = blocker(counts, uploadsInFlight);

  const close = (): void => {
    setError("");
    onClose();
  };

  const confirm = async (): Promise<void> => {
    if (busy) return; // one request at a time
    setBusy(true);
    setError("");
    try {
      await deleteAll();
      onDeleted();
    } catch (e) {
      setError(e instanceof Error ? e.message : "A törlés nem sikerült. Próbáld újra.");
    } finally {
      setBusy(false);
    }
  };

  const label = busy ? "Törlés…" : invoiceCount ? `${hufNumber.format(invoiceCount)} számla végleges törlése` : "Végleges törlés";

  return (
    <Modal
      open={open}
      onClose={close}
      busy={busy}
      className="modal modal--confirm"
      role="alertdialog"
      labelledBy="reset-title"
      describedBy="reset-desc"
    >
      <div className="modal__header">
        <h2 className="modal__title modal__title--danger" id="reset-title">
          <Icon name="trash-2" />
          Adatok törlése
        </h2>
        <button type="button" className="icon-btn" data-close aria-label="Bezárás">
          <Icon name="x" />
        </button>
      </div>
      <div className="modal__body">
        <p id="reset-desc">
          A törlés az aktuális adatkészletet üríti ki. <strong>A művelet nem vonható vissza.</strong>
        </p>
        <div className="reset-list">
          <h3 className="section-label">Törlődik</h3>
          <ul>
            <li>
              <Icon name="receipt" />
              <span>
                <strong className="num">{hufNumber.format(invoiceCount)}</strong> feldolgozott számla és a belőlük készült
                kimutatás (diagram, cégenkénti összesítő, számlalista)
              </span>
            </li>
            <li>
              <Icon name="files" />
              <span>
                <strong className="num">{hufNumber.format(counts?.total ?? 0)}</strong> feltöltött fájl a feldolgozási
                naplóval együtt (a hibás és duplikált fájlokat is beleértve)
              </span>
            </li>
          </ul>
          <h3 className="section-label">Megmarad</h3>
          <ul className="reset-list--keep">
            <li>
              <Icon name="landmark" />
              <span>A már lekért MNB-árfolyamok, így egy újabb feltöltés nem kérdezi le őket újra</span>
            </li>
          </ul>
        </div>
        {block && (
          <div className="callout callout--warning">
            <Icon name="loader-circle" className="spin" />
            <div>{block}</div>
          </div>
        )}
        {error && (
          <p className="form-error" role="alert">
            {error}
          </p>
        )}
      </div>
      <div className="modal__footer">
        <button type="button" className="btn btn--ghost" data-close data-autofocus>
          Mégse
        </button>
        <button
          type="button"
          className="btn btn--danger"
          disabled={busy || Boolean(block) || !counts?.total}
          onClick={(ev) => {
            ev.currentTarget.blur();
            void confirm();
          }}
        >
          <Icon name="trash-2" />
          <span>{label}</span>
        </button>
      </div>
    </Modal>
  );
}

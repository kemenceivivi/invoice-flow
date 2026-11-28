import { useCallback, useEffect, useRef, useState } from "react";
import {
  fetchDocuments,
  fetchReport,
  fetchSettings,
  type DocumentRow,
  type Report,
  type Settings,
} from "./api";

const POLL_MS = 2000;

export interface AppData {
  settings: Settings | null;
  documents: DocumentRow[];
  report: Report | null;
  refresh(): Promise<void>;
  error: string | null;
}

/** Work the backend is still doing on its own: queue, processing and a fresh FX wait. */
function isBusy(documents: DocumentRow[]): boolean {
  return documents.some(
    (d) =>
      d.status === "queued" ||
      d.status === "processing" ||
      // Just accepted, the FX stage follows the queue; a waiting_fx with an issue
      // (MNB outage, future date) is not progressing by itself.
      (d.status === "waiting_fx" && d.issues.length === 0),
  );
}

export function useAppData(): AppData {
  const [settings, setSettings] = useState<Settings | null>(null);
  const [documents, setDocuments] = useState<DocumentRow[]>([]);
  const [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState<string | null>(null);
  const timer = useRef<number | null>(null);

  const load = useCallback(async () => {
    try {
      const [docs, rep] = await Promise.all([fetchDocuments(), fetchReport()]);
      setDocuments(docs);
      setReport(rep);
      setError(null);
      return docs;
    } catch (e) {
      setError(e instanceof Error ? e.message : "Ismeretlen hiba.");
      return null;
    }
  }, []);

  const schedule = useCallback(
    (docs: DocumentRow[] | null) => {
      if (timer.current !== null) {
        window.clearTimeout(timer.current);
        timer.current = null;
      }
      if (docs && isBusy(docs)) {
        timer.current = window.setTimeout(() => {
          void load().then(schedule);
        }, POLL_MS);
      }
    },
    [load],
  );

  const refresh = useCallback(async () => {
    schedule(await load());
  }, [load, schedule]);

  useEffect(() => {
    fetchSettings()
      .then(setSettings)
      .catch(() => setSettings(null));
    void refresh();
    return () => {
      if (timer.current !== null) window.clearTimeout(timer.current);
    };
  }, [refresh]);

  return { settings, documents, report, refresh, error };
}

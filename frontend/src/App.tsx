import { useCallback, useEffect, useRef, useState } from "react";
import { retryDocument, retryFx } from "./api";
import CashflowChart from "./components/CashflowChart";
import DocumentLog, { type LogFilter } from "./components/DocumentLog";
import { Icon } from "./components/Icon";
import InvoiceDrawer from "./components/InvoiceDrawer";
import InvoiceList from "./components/InvoiceList";
import Kpis, { ReportAlerts } from "./components/Kpis";
import PartnerTable from "./components/PartnerTable";
import { ResetDialog } from "./components/ResetDialog";
import { ActionBar, PageFooter, Sidebar, Topbar, type ShellProps } from "./components/Shell";
import { useToast } from "./components/Toasts";
import UploadDialog from "./components/UploadDialog";
import { countDocuments } from "./documentStats";
import { scrollBehavior } from "./dom";
import { useAppData } from "./useAppData";

export default function App() {
  const toast = useToast();
  const { settings, documents, report, refresh, error } = useAppData();
  const [openId, setOpenId] = useState<number | null>(null);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [resetOpen, setResetOpen] = useState(false);
  const [uploadsInFlight, setUploadsInFlight] = useState(0);
  const [logOpen, setLogOpen] = useState(false);
  const [logFilter, setLogFilter] = useState<LogFilter>("all");
  const [retrying, setRetrying] = useState<ReadonlySet<number>>(new Set());
  const [fxBusy, setFxBusy] = useState(false);

  const counts = countDocuments(documents);
  const loading = report === null && error === null;
  const openRow = documents.find((d) => d.id === openId) ?? null;
  const closeDrawer = useCallback(() => setOpenId(null), []);

  // Announce the end of a processing run.
  const wasPending = useRef(false);
  useEffect(() => {
    if (wasPending.current && counts.pending === 0 && counts.total > 0) {
      const open = counts.error + counts.review + counts.waitingFx;
      if (open) toast(`A feldolgozás befejeződött. ${open} tétel teendővel, részletek a naplóban.`, "warning", 7000);
      else toast("A feldolgozás befejeződött.", "success");
    }
    wasPending.current = counts.pending > 0;
  }, [counts.pending, counts.total, counts.error, counts.review, counts.waitingFx, toast]);

  function openUpload() {
    setOpenId(null);
    setUploadOpen(true);
  }

  function openReset() {
    setOpenId(null);
    setUploadOpen(false);
    setResetOpen(true);
  }

  /** Opens the log filtered to the files that need attention. */
  function showProblems() {
    setLogFilter("problem");
    setLogOpen(true);
    requestAnimationFrame(() =>
      document.getElementById("naplo-log")?.scrollIntoView({ behavior: scrollBehavior, block: "start" }),
    );
  }

  async function retry(id: number) {
    setRetrying((s) => new Set(s).add(id));
    try {
      await retryDocument(id);
      toast("A fájl újra sorba került.", "info");
    } catch (e) {
      toast(e instanceof Error ? e.message : "A művelet nem sikerült.", "danger", 7000);
    } finally {
      setRetrying((s) => {
        const next = new Set(s);
        next.delete(id);
        return next;
      });
      await refresh();
    }
  }

  async function retryRates() {
    setFxBusy(true);
    try {
      await retryFx();
      toast("Az árfolyamok lekérése újraindult.", "info");
    } catch (e) {
      toast(e instanceof Error ? e.message : "A művelet nem sikerült.", "danger", 7000);
    } finally {
      setFxBusy(false);
      await refresh();
    }
  }

  async function onDeleted() {
    setResetOpen(false);
    setLogOpen(false);
    toast("Minden dokumentum és számla törölve. Az MNB-árfolyamok megmaradtak.", "success");
    await refresh();
    window.scrollTo({ top: 0, behavior: scrollBehavior });
  }

  const shell: ShellProps = {
    counts: loading ? null : counts,
    invoiceCount: counts.completed,
    uploadsInFlight,
    onUpload: openUpload,
    onReset: openReset,
    onShowProblems: showProblems,
  };

  return (
    <>
      <a className="skip-link" href="#main">
        Ugrás a tartalomra
      </a>
      <div className="app">
        <Sidebar {...shell} />
        <Topbar errors={counts.error} />
        <main className="workspace" id="main" tabIndex={-1}>
          <header className="page-header">
            <p className="eyebrow">Bejövő és kimenő számlák · bruttó, HUF</p>
            <h1 className="page-title">Cash-flow kimutatás</h1>
          </header>
          {error && (
            <div className="callout callout--danger section" role="alert">
              <Icon name="circle-x" />
              <div>{error}</div>
            </div>
          )}
          <Kpis report={report} counts={counts} />
          <ReportAlerts
            report={report}
            fxBusy={fxBusy}
            onRetryFx={() => void retryRates()}
            onShowProblems={showProblems}
          />
          <CashflowChart report={report} />
          <PartnerTable report={report} documents={documents} />
          <InvoiceList documents={documents} loading={loading} onOpen={setOpenId} />
          <DocumentLog
            documents={documents}
            loading={loading}
            open={logOpen}
            onOpenChange={setLogOpen}
            filter={logFilter}
            onFilter={setLogFilter}
            retrying={retrying}
            onRetry={(id) => void retry(id)}
            onOpen={setOpenId}
          />
          <PageFooter />
        </main>
      </div>
      <ActionBar {...shell} />

      <InvoiceDrawer row={openRow} onClose={closeDrawer} onOpen={setOpenId} onChanged={refresh} />
      <UploadDialog
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
        documents={documents}
        settings={settings}
        onInFlight={setUploadsInFlight}
        onUploaded={refresh}
      />
      <ResetDialog
        open={resetOpen}
        onClose={() => setResetOpen(false)}
        counts={counts}
        invoiceCount={counts.completed}
        uploadsInFlight={uploadsInFlight}
        onDeleted={() => void onDeleted()}
      />
    </>
  );
}

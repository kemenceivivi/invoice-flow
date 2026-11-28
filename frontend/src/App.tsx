import CashflowChart from "./components/CashflowChart";
import InvoiceTable from "./components/InvoiceTable";
import PartnerTable from "./components/PartnerTable";
import UploadZone from "./components/UploadZone";
import type { Report } from "./api";
import { useAppData } from "./useAppData";

function excludedLine(report: Report | null): string | null {
  if (!report) return null;
  const { review, waiting_fx, error } = report.excluded;
  const parts = [
    review ? `${review} ellenőrzendő` : null,
    waiting_fx ? `${waiting_fx} árfolyamra vár` : null,
    error ? `${error} hibás` : null,
  ].filter(Boolean);
  return parts.length ? `A kimutatásból kimaradt: ${parts.join(", ")}.` : null;
}

export default function App() {
  const { settings, documents, report, refresh, error } = useAppData();
  const excluded = excludedLine(report);

  return (
    <main>
      <h1>InvoiceFlow – cash-flow kimutatás</h1>
      {error && <p className="error">{error}</p>}
      <UploadZone documents={documents} settings={settings} onUploaded={refresh} />
      <section className="card">
        <h2>Bruttó forintösszeg fizetési határidő szerint</h2>
        {excluded && <p className="excluded">{excluded}</p>}
        <CashflowChart months={report?.months ?? []} />
      </section>
      <section className="card">
        <h2>Partnerenkénti összesítő</h2>
        <PartnerTable partners={report?.partners ?? []} />
      </section>
      <section className="card">
        <h2>Számlalista</h2>
        <InvoiceTable documents={documents} onChanged={refresh} />
      </section>
    </main>
  );
}

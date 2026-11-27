import { useEffect, useState } from "react";
import { fetchHealth, type HealthResponse } from "./api";

type HealthState =
  | { kind: "loading" }
  | { kind: "loaded"; health: HealthResponse }
  | { kind: "unreachable" };

export default function App() {
  const [state, setState] = useState<HealthState>({ kind: "loading" });

  useEffect(() => {
    fetchHealth()
      .then((health) => setState({ kind: "loaded", health }))
      .catch(() => setState({ kind: "unreachable" }));
  }, []);

  return (
    <main>
      <h1>InvoiceFlow</h1>
      <p>Backend: {describe(state)}</p>
    </main>
  );
}

function describe(state: HealthState): string {
  switch (state.kind) {
    case "loading":
      return "ellenőrzés…";
    case "unreachable":
      return "nem elérhető";
    case "loaded":
      return `${state.health.status} (adatbázis: ${state.health.database})`;
  }
}

import type { PartnerTotal } from "../api";
import { formatHuf } from "../format";

export default function PartnerTable({ partners }: { partners: PartnerTotal[] }) {
  if (partners.length === 0) {
    return <p className="empty">Nincs partner.</p>;
  }
  return (
    <div className="scroll">
      <table className="partners">
        <thead>
          <tr>
            <th />
            {partners.map((p) => (
              <th key={p.id} className="num" title={p.name_variants.join("\n")}>
                {p.name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          <tr>
            <th>Össz bejövő</th>
            {partners.map((p) => (
              <td key={p.id} className="num">
                {formatHuf(p.incoming)}
              </td>
            ))}
          </tr>
          <tr>
            <th>Össz kimenő</th>
            {partners.map((p) => (
              <td key={p.id} className="num">
                {formatHuf(p.outgoing)}
              </td>
            ))}
          </tr>
        </tbody>
      </table>
    </div>
  );
}

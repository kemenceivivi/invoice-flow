import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { MonthPoint } from "../api";
import { formatHuf } from "../format";

const compact = new Intl.NumberFormat("hu-HU", { notation: "compact", maximumFractionDigits: 1 });

export default function CashflowChart({ months }: { months: MonthPoint[] }) {
  if (months.length === 0) {
    return <p className="empty">Még nincs kész számla, a diagram üres.</p>;
  }
  return (
    <ResponsiveContainer width="100%" height={340}>
      <LineChart data={months} margin={{ top: 8, right: 24, bottom: 32, left: 24 }}>
        <CartesianGrid strokeDasharray="3 3" />
        <XAxis
          dataKey="month"
          label={{ value: "Fizetési határidő (hónap)", position: "insideBottom", offset: -20 }}
        />
        <YAxis
          width={90}
          tickFormatter={(v: number) => `${compact.format(v)} Ft`}
          label={{ value: "Bruttó összeg (Ft)", angle: -90, position: "insideLeft", offset: -12 }}
        />
        <Tooltip formatter={(v) => formatHuf(Number(v))} />
        <Legend verticalAlign="top" />
        <Line
          type="monotone"
          dataKey="incoming"
          name="Bejövő"
          stroke="var(--incoming)"
          strokeWidth={2}
        />
        <Line
          type="monotone"
          dataKey="outgoing"
          name="Kimenő"
          stroke="var(--outgoing)"
          strokeWidth={2}
        />
      </LineChart>
    </ResponsiveContainer>
  );
}

import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { MonthPoint, Report } from "../api";
import { reducedMotion } from "../dom";
import { formatHuf, formatSigned, hufCompact } from "../format";
import { useMediaQuery } from "../hooks/useMediaQuery";
import { Icon } from "./Icon";
import { EmptyState, Skeleton } from "./ui";

interface DotProps {
  cx?: number;
  cy?: number;
}

/** The two series differ in marker shape, not only in colour. */
function DiamondDot({ cx, cy, size }: DotProps & { size: number }) {
  if (cx === undefined || cy === undefined) return null;
  return (
    <path
      d={`M${cx} ${cy - size}L${cx + size} ${cy}L${cx} ${cy + size}L${cx - size} ${cy}Z`}
      fill="#fff"
      stroke="var(--in)"
      strokeWidth={2}
    />
  );
}

interface TooltipProps {
  active?: boolean;
  payload?: readonly { payload?: MonthPoint }[];
}

function ChartTooltip({ active, payload }: TooltipProps) {
  const point = payload?.[0]?.payload;
  if (!active || !point) return null;
  return (
    <div className="chart-tooltip">
      <div className="chart-tooltip__title">Fizetési határidő: {point.month}</div>
      <div>Kimenő számlák: {formatHuf(point.outgoing)}</div>
      <div>Bejövő számlák: {formatHuf(point.incoming)}</div>
      <div className="chart-tooltip__total">Egyenleg: {formatSigned(point.outgoing - point.incoming)}</div>
    </div>
  );
}

const TICK = { fill: "var(--text-3)", fontSize: 12 };
const LABEL = { fill: "var(--text-3)", fontSize: 12, fontWeight: 500 };

function Chart({ months }: { months: MonthPoint[] }) {
  const narrow = useMediaQuery("(max-width: 639px)");
  return (
    <ResponsiveContainer width="100%" height="100%">
      <LineChart data={months} margin={{ top: 12, right: 24, bottom: narrow ? 0 : 24, left: narrow ? 0 : 16 }}>
        <CartesianGrid vertical={false} stroke="#eef2f7" />
        <XAxis
          dataKey="month"
          tick={TICK}
          tickLine={false}
          axisLine={{ stroke: "var(--border-strong)" }}
          minTickGap={12}
          padding={{ left: 12, right: 12 }}
          label={
            narrow
              ? undefined
              : { value: "Fizetési határidő (hónap)", position: "insideBottom", offset: -16, ...LABEL }
          }
        />
        <YAxis
          width={narrow ? 64 : 88}
          tick={TICK}
          tickLine={false}
          axisLine={false}
          tickFormatter={(v: number) => `${hufCompact.format(v)} Ft`}
          label={
            narrow
              ? undefined
              : {
                  value: "Bruttó összeg (HUF)",
                  angle: -90,
                  position: "insideLeft",
                  style: { textAnchor: "middle" },
                  ...LABEL,
                }
          }
        />
        <Tooltip content={<ChartTooltip />} />
        <Line
          type="monotone"
          dataKey="outgoing"
          stroke="var(--out)"
          strokeWidth={2.5}
          dot={{ r: 4, fill: "#fff", stroke: "var(--out)", strokeWidth: 2 }}
          activeDot={{ r: 6 }}
          isAnimationActive={!reducedMotion}
          animationDuration={400}
        />
        <Line
          type="monotone"
          dataKey="incoming"
          stroke="var(--in)"
          strokeWidth={2.5}
          dot={<DiamondDot size={5} />}
          activeDot={<DiamondDot size={7} />}
          isAnimationActive={!reducedMotion}
          animationDuration={400}
        />
      </LineChart>
    </ResponsiveContainer>
  );
}

/** a) Monthly cash flow by payment due date. */
export default function CashflowChart({ report }: { report: Report | null }) {
  return (
    <section id="cashflow" className="section" aria-labelledby="cashflow-title">
      <div className="card">
        <div className="card__header card__header--wrap">
          <div>
            <h2 className="card__title" id="cashflow-title">
              <Icon name="chart-line" />
              Cash-flow fizetési határidő szerint
            </h2>
            <p className="card__subtitle">
              Bruttó összeg havonta, HUF · a hónapok folytonosak, az üres hónap nulla
            </p>
          </div>
          <div className="legend">
            <span className="legend__item legend__item--out">Kimenő számlák (bevétel)</span>
            <span className="legend__item legend__item--in">Bejövő számlák (kiadás)</span>
          </div>
        </div>
        {!report ? (
          <Skeleton />
        ) : (
          <div className="card__body">
            {report.months.length ? (
              <div
                className="chart-wrap"
                role="img"
                aria-label="Havi bejövő és kimenő számlák összege forintban, fizetési határidő szerint"
              >
                <Chart months={report.months} />
              </div>
            ) : (
              <EmptyState
                icon="chart-line"
                title="Még nincs kész számla"
                text="Tölts fel PDF-számlákat, és itt megjelenik a havi bejövő és kimenő összeg."
              />
            )}
          </div>
        )}
      </div>
    </section>
  );
}

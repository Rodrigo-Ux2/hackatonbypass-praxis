"use client";

import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

type Point = { date: string; margin_pct: number | null; sales_cop: number };

const short = new Intl.DateTimeFormat("es-CO", { day: "numeric", month: "short", timeZone: "UTC" });
const weights = new Intl.NumberFormat("es-CO", { style: "currency", currency: "COP", maximumFractionDigits: 0 });
const dateLabel = (iso: string) => short.format(new Date(`${iso.slice(0, 10)}T00:00:00Z`));
const percentage = (v: number) => `${v.toLocaleString("es-CO", { maximumFractionDigits: 1 })}%`;

function Read({ active, payload }: { active?: boolean; payload?: { payload: Point }[] }) {
  if (!active || !payload?.length) return null;
  const { date, margin_pct, sales_cop } = payload[0].payload;
  return (
    <div className="rounded-doc border border-line bg-paper px-3 py-2 text-[13px] shadow-[0_2px_6px_rgba(15,35,65,0.12)]">
      <p className="figure text-[15px] font-semibold text-ink">{margin_pct == null ? "Sin ventas" : percentage(margin_pct)}</p>
      <p className="text-ink-2">Ventas {weights.format(sales_cop)}</p>
      <p className="font-mono text-ink-3">7 días al {dateLabel(date)}</p>
    </div>
  );
}

/** Margin of 7-day windows of a line, with the OPE-POL-007 minimum as a dashed threshold. */
export function MarginChart({ line, series, min_value }: { line: string; series: Point[]; min_value: number }) {
  const values = [...series.map((p) => p.margin_pct).filter((v): v is number => v != null), min_value];
  const domain: [number, number] = [Math.floor(Math.min(...values) - 1.5), Math.ceil(Math.max(...values) + 1.5)];
  return (
    <div className="h-36 w-full" role="img"
      aria-label={`Margen de ${line} en ventanas de 7 días frente al mínimo de ${percentage(min_value)}; los valores están en la tabla.`}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={series} margin={{ top: 6, right: 12, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} stroke="var(--line-soft)" strokeWidth={1} />
          <XAxis dataKey="date" tickFormatter={dateLabel} tick={{ fill: "var(--ink-3)", fontSize: 11 }}
            tickLine={false} axisLine={{ stroke: "var(--line)" }} minTickGap={24} />
          <YAxis domain={domain} tick={{ fill: "var(--ink-3)", fontSize: 11 }} tickLine={false} axisLine={false}
            width={36} tickFormatter={(v: number) => `${v}%`} />
          <ReferenceLine y={min_value} stroke="var(--ink-3)" strokeWidth={1} strokeDasharray="4 3" ifOverflow="extendDomain"
            label={{ value: `Mínimo ${percentage(min_value)}`, position: "insideBottomRight", fill: "var(--ink-2)", fontSize: 11 }} />
          <Tooltip content={<Read />} cursor={{ stroke: "var(--ink-3)", strokeWidth: 1 }} isAnimationActive={false} />
          <Line type="linear" dataKey="margin_pct" stroke="var(--chart)" strokeWidth={2} strokeLinejoin="round"
            strokeLinecap="round" dot={false} connectNulls={false}
            activeDot={{ r: 5, fill: "var(--chart)", stroke: "var(--paper)", strokeWidth: 2 }} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

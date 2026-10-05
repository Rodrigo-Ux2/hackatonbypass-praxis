"use client";

import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

type Point = { x: string; y: number };

function Read({ active, payload }: { active?: boolean; payload?: { payload: Point }[] }) {
  if (!active || !payload?.length) return null;
  const { x, y } = payload[0].payload;
  return (
    <div className="rounded-doc border border-line bg-paper px-3 py-2 text-[13px] shadow-[0_2px_6px_rgba(15,35,65,0.12)]">
      <p className="figure text-[15px] font-semibold text-ink">
        {y.toLocaleString("es-CO")}
      </p>
      <p className="font-mono text-ink-3">{x}</p>
    </div>
  );
}

/** A single series over time: 2 px line, no legend (the title names it), readout on hover. */
export function AnnexChart({ points, title }: { points: Point[]; title: string }) {
  return (
    <figure className="mt-4">
      <figcaption className="text-[14px] font-semibold text-ink-2">{title}</figcaption>
      <div className="mt-2 h-48 w-full" role="img" aria-label={`Gráfico de ${title}; los valores están en la tabla del anexo.`}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={points} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke="var(--line-soft)" strokeWidth={1} />
            <XAxis
              dataKey="x"
              tick={{ fill: "var(--ink-3)", fontSize: 12 }}
              tickLine={false}
              axisLine={{ stroke: "var(--line)" }}
              minTickGap={16}
            />
            <YAxis
              tick={{ fill: "var(--ink-3)", fontSize: 12 }}
              tickLine={false}
              axisLine={false}
              width={44}
              tickFormatter={(v: number) => v.toLocaleString("es-CO")}
            />
            <Tooltip
              content={<Read />}
              cursor={{ stroke: "var(--ink-3)", strokeWidth: 1 }}
              isAnimationActive={false}
            />
            <Line
              type="linear"
              dataKey="y"
              stroke="var(--chart)"
              strokeWidth={2}
              strokeLinejoin="round"
              strokeLinecap="round"
              dot={false}
              activeDot={{ r: 5, fill: "var(--chart)", stroke: "var(--paper)", strokeWidth: 2 }}
              isAnimationActive={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}

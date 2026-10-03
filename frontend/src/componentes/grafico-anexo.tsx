"use client";

import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

type Punto = { x: string; y: number };

function Lectura({ active, payload }: { active?: boolean; payload?: { payload: Punto }[] }) {
  if (!active || !payload?.length) return null;
  const { x, y } = payload[0].payload;
  return (
    <div className="rounded-doc border border-linea bg-papel px-3 py-2 text-[13px] shadow-[0_2px_6px_rgba(15,35,65,0.12)]">
      <p className="cifra text-[15px] font-semibold text-tinta">
        {y.toLocaleString("es-CO")}
      </p>
      <p className="font-mono text-tinta-3">{x}</p>
    </div>
  );
}

/** Una sola serie en el tiempo: línea de 2 px, sin leyenda (el título la nombra), lectura al pasar el cursor. */
export function GraficoAnexo({ puntos, titulo }: { puntos: Punto[]; titulo: string }) {
  return (
    <figure className="mt-4">
      <figcaption className="text-[14px] font-semibold text-tinta-2">{titulo}</figcaption>
      <div className="mt-2 h-48 w-full" role="img" aria-label={`Gráfico de ${titulo}; los valores están en la tabla del anexo.`}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={puntos} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke="var(--linea-suave)" strokeWidth={1} />
            <XAxis
              dataKey="x"
              tick={{ fill: "var(--tinta-3)", fontSize: 12 }}
              tickLine={false}
              axisLine={{ stroke: "var(--linea)" }}
              minTickGap={16}
            />
            <YAxis
              tick={{ fill: "var(--tinta-3)", fontSize: 12 }}
              tickLine={false}
              axisLine={false}
              width={44}
              tickFormatter={(v: number) => v.toLocaleString("es-CO")}
            />
            <Tooltip
              content={<Lectura />}
              cursor={{ stroke: "var(--tinta-3)", strokeWidth: 1 }}
              isAnimationActive={false}
            />
            <Line
              type="linear"
              dataKey="y"
              stroke="var(--grafico)"
              strokeWidth={2}
              strokeLinejoin="round"
              strokeLinecap="round"
              dot={false}
              activeDot={{ r: 5, fill: "var(--grafico)", stroke: "var(--papel)", strokeWidth: 2 }}
              isAnimationActive={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}

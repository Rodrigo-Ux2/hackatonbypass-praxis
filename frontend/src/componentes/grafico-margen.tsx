"use client";

import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

type Punto = { fecha: string; margen_pct: number | null; ventas_cop: number };

const corta = new Intl.DateTimeFormat("es-CO", { day: "numeric", month: "short", timeZone: "UTC" });
const pesos = new Intl.NumberFormat("es-CO", { style: "currency", currency: "COP", maximumFractionDigits: 0 });
const etiquetaFecha = (iso: string) => corta.format(new Date(`${iso.slice(0, 10)}T00:00:00Z`));
const porcentaje = (v: number) => `${v.toLocaleString("es-CO", { maximumFractionDigits: 1 })}%`;

function Lectura({ active, payload }: { active?: boolean; payload?: { payload: Punto }[] }) {
  if (!active || !payload?.length) return null;
  const { fecha, margen_pct, ventas_cop } = payload[0].payload;
  return (
    <div className="rounded-doc border border-linea bg-papel px-3 py-2 text-[13px] shadow-[0_2px_6px_rgba(26,26,26,0.12)]">
      <p className="cifra text-[15px] font-semibold text-tinta">{margen_pct == null ? "Sin ventas" : porcentaje(margen_pct)}</p>
      <p className="text-tinta-2">Ventas {pesos.format(ventas_cop)}</p>
      <p className="font-mono text-tinta-3">7 días al {etiquetaFecha(fecha)}</p>
    </div>
  );
}

/** Margen de ventanas de 7 días de una línea, con el mínimo de OPE-POL-007 como umbral discontinuo. */
export function GraficoMargen({ linea, serie, minimo }: { linea: string; serie: Punto[]; minimo: number }) {
  const valores = [...serie.map((p) => p.margen_pct).filter((v): v is number => v != null), minimo];
  const dominio: [number, number] = [Math.floor(Math.min(...valores) - 1.5), Math.ceil(Math.max(...valores) + 1.5)];
  return (
    <div className="h-36 w-full" role="img"
      aria-label={`Margen de ${linea} en ventanas de 7 días frente al mínimo de ${porcentaje(minimo)}; los valores están en la tabla.`}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={serie} margin={{ top: 6, right: 12, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} stroke="var(--linea-suave)" strokeWidth={1} />
          <XAxis dataKey="fecha" tickFormatter={etiquetaFecha} tick={{ fill: "var(--tinta-3)", fontSize: 11 }}
            tickLine={false} axisLine={{ stroke: "var(--linea)" }} minTickGap={24} />
          <YAxis domain={dominio} tick={{ fill: "var(--tinta-3)", fontSize: 11 }} tickLine={false} axisLine={false}
            width={36} tickFormatter={(v: number) => `${v}%`} />
          <ReferenceLine y={minimo} stroke="var(--tinta-3)" strokeWidth={1} strokeDasharray="4 3" ifOverflow="extendDomain"
            label={{ value: `Mínimo ${porcentaje(minimo)}`, position: "insideBottomRight", fill: "var(--tinta-2)", fontSize: 11 }} />
          <Tooltip content={<Lectura />} cursor={{ stroke: "var(--tinta-3)", strokeWidth: 1 }} isAnimationActive={false} />
          <Line type="linear" dataKey="margen_pct" stroke="var(--grafico)" strokeWidth={2} strokeLinejoin="round"
            strokeLinecap="round" dot={false} connectNulls={false}
            activeDot={{ r: 5, fill: "var(--grafico)", stroke: "var(--papel)", strokeWidth: 2 }} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

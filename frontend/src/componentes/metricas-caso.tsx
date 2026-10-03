import { MarcaAnexo, Nota } from "@/componentes/etiquetas";
import type { Alerta } from "@/lib/api";
import { formatoNumero, formatoPesos } from "@/lib/formato";

type Metrica = Alerta["metricas"][number];

const valor = (v: number, unidad: string) => (unidad === "COP" ? formatoPesos(v) : `${formatoNumero(v)} ${unidad}`);
const nombre = (m: Metrica) => m.nombre.replaceAll("_", " ");

/** Cada métrica que disparó la alerta contra su referencia: dos barras a la misma escala y la diferencia. */
export function MetricasCaso({ metricas, letra }: { metricas: Metrica[]; letra: (queryId: string) => string | undefined }) {
  if (metricas.length === 0) return null;
  return (
    <ul className="space-y-5">
      {metricas.map((m) => {
        const base = m.linea_base ?? null;
        const escala = Math.max(Math.abs(m.valor), Math.abs(base ?? 0)) || 1;
        const diferencia = base === null ? null : m.valor - base;
        return (
          <li key={`${m.nombre}:${m.query_id}`}>
            <p className="flex items-baseline justify-between gap-3">
              <span className="text-[14px] text-tinta-2 first-letter:uppercase">
                {nombre(m)}
                <MarcaAnexo letra={letra(m.query_id)} />
                {m.umbral && <Nota texto={`Umbral: ${m.umbral}`} />}
              </span>
              {diferencia !== null && diferencia !== 0 && (
                <span className="cifra shrink-0 font-display text-[18px] font-semibold text-tinta">
                  {diferencia > 0 ? "▲" : "▼"} {valor(Math.abs(diferencia), m.unidad)}
                </span>
              )}
            </p>
            {base !== null && (
              <div className="mt-2 space-y-1.5" aria-hidden>
                <div className="flex items-center gap-2">
                  <span className="w-16 shrink-0 text-[12px] text-tinta-3">Actual</span>
                  <span className="h-2.5 flex-1"><span className="block h-full bg-marino" style={{ width: `${Math.max(2, (Math.abs(m.valor) / escala) * 100)}%` }} /></span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="w-16 shrink-0 text-[12px] text-tinta-3">Referencia</span>
                  <span className="h-2.5 flex-1"><span className="block h-full bg-linea" style={{ width: `${Math.max(2, (Math.abs(base) / escala) * 100)}%` }} /></span>
                </div>
              </div>
            )}
            <p className={`cifra mt-1.5 text-[13px] ${base === null ? "text-tinta-2" : "text-tinta-3"}`}>
              Actual <span className={base === null ? "font-semibold text-tinta" : ""}>{valor(m.valor, m.unidad)}</span>
              {base !== null && <> · referencia {valor(base, m.unidad)}</>}

            </p>
          </li>
        );
      })}
    </ul>
  );
}

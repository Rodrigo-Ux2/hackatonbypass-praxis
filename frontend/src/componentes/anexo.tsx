import { GraficoAnexo } from "@/componentes/grafico-anexo";
import type { ConsultaRegistrada } from "@/lib/api";
import { formatoFechaCorta, formatoValor } from "@/lib/formato";

const PERIODO = /^\d{4}-\d{2}(-\d{2})?$/;

/** Si la consulta es una serie de tiempo (periodo + número), devuelve los puntos ordenados para graficar. */
function serieTemporal(consulta: ConsultaRegistrada) {
  const { columnas, filas } = consulta;
  const indiceValor = columnas.findIndex((_, i) => i > 0 && filas.every((f) => typeof f[i] === "number"));
  if (filas.length < 4 || indiceValor < 0 || !filas.every((f) => PERIODO.test(String(f[0])))) return null;
  const puntos = filas
    .map((f) => ({ x: String(f[0]), y: f[indiceValor] as number }))
    .sort((a, b) => a.x.localeCompare(b.x));
  return { puntos, columna: columnas[indiceValor] };
}

const legible = (columna: string) => columna.replaceAll("_", " ");

export function Anexo({ letra, consulta, prefijo = "" }: { letra: string; consulta: ConsultaRegistrada; prefijo?: string }) {
  const serie = serieTemporal(consulta);
  return (
    <section id={`${prefijo}anexo-${letra}`} aria-labelledby={`${prefijo}anexo-${letra}-titulo`} className="min-w-0 scroll-mt-6 border-t border-linea pt-6 [overflow-wrap:anywhere]">
      <header className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
        <h3 id={`${prefijo}anexo-${letra}-titulo`} className="min-w-0 font-mono text-[15px] font-bold">
          <span className="mr-2 rounded-doc bg-ambar-suave px-2 py-0.5 text-ambar-tinta">Anexo {letra}</span>
          {consulta.nombre}
        </h3>
        <p className="min-w-0 font-mono text-[13px] text-tinta-3">
          {consulta.query_id} · corte {formatoFechaCorta(consulta.fecha_corte)} · sql {consulta.sql_hash}
        </p>
      </header>
      {Object.keys(consulta.parametros).length > 0 && (
        <p className="mt-1 font-mono text-[13px] text-tinta-3">
          {Object.entries(consulta.parametros)
            .map(([k, v]) => `${k} = ${Array.isArray(v) ? v.join(", ") : String(v)}`)
            .join(" · ")}
        </p>
      )}
      {serie && <GraficoAnexo puntos={serie.puntos} titulo={legible(serie.columna)} />}
      <div className="mt-4 overflow-x-auto">
        <table className="min-w-max border-collapse text-[14px]">
          <thead>
            <tr className="border-b border-linea text-left">
              {consulta.columnas.map((c, i) => (
                <th
                  key={c}
                  scope="col"
                  className={`py-2 pr-6 font-semibold text-tinta-2 ${typeof consulta.filas[0]?.[i] === "number" ? "text-right" : ""}`}
                >
                  {legible(c)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="cifra">
            {consulta.filas.map((fila, i) => (
              <tr key={i} className="border-b border-linea-suave">
                {fila.map((valor, j) => (
                  <td key={j} className={`py-1.5 pr-6 ${typeof valor === "number" ? "text-right" : ""}`}>
                    {formatoValor(valor)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        {consulta.recortado && <p className="mt-2 text-[13px] text-tinta-3">Resultado recortado por tamaño.</p>}
      </div>
    </section>
  );
}

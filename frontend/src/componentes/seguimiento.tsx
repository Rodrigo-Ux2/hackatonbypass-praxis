import { MarcaAnexo, Resultado } from "@/componentes/etiquetas";
import type { VerificacionResultado as Revision } from "@/lib/api";
import { formatoFechaCorta } from "@/lib/formato";

const HORIZONTES = [7, 30, 60];
const DIA_MS = 86_400_000;

function sumarDias(iso: string, dias: number): string {
  return new Date(new Date(`${iso.slice(0, 10)}T00:00:00Z`).getTime() + dias * DIA_MS).toISOString();
}

/** Qué pasó después de ejecutar: revisiones a 7, 30 y 60 días simulados, con las pendientes a la vista. */
export function Seguimiento({
  revisiones,
  letras,
}: {
  revisiones: Revision[];
  letras: Map<string, string>;
}) {
  const porHorizonte = new Map(revisiones.map((r) => [r.horizonte_dias, r]));
  const ejecucion = revisiones[0]?.fecha_ejecucion;
  const cerrada = revisiones.some((r) => r.resultado !== "en_curso");
  const pendientes = cerrada ? [] : HORIZONTES.filter((h) => !porHorizonte.has(h));

  return (
    <section aria-labelledby="seguimiento-titulo" className="mt-10 max-w-[68ch]">
      <h2 id="seguimiento-titulo" className="text-[15px] font-semibold tracking-[0.04em] text-tinta-3 uppercase">
        Qué pasó después
      </h2>
      <p className="mt-2 text-[15px] text-tinta-2">
        Centinela revisa el resultado a los 7, 30 y 60 días de la ejecución, con los datos de cada fecha.{" "}
        {cerrada
          ? "El seguimiento quedó cerrado."
          : `${revisiones.length} de ${HORIZONTES.length} revisiones hechas.`}
      </p>

      <ol className="mt-5 border-l border-linea">
        {revisiones.map((r) => {
          const marcas = [...new Set(r.metricas.map((m) => m.query_id))];
          return (
            <li key={r.horizonte_dias} className="relative pb-6 pl-5 last:pb-0">
              <span aria-hidden className="absolute top-[7px] -left-[5px] size-[9px] rounded-doc bg-tinta" />
              <p className="flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-[14px] text-tinta-2">
                <span>
                  +{r.horizonte_dias} días · {formatoFechaCorta(r.fecha_revision)}
                </span>
                <Resultado resultado={r.resultado} />
              </p>
              <p className="mt-1.5 text-[16px] text-pretty">
                {r.resumen}
                {marcas.map((q) => (
                  <MarcaAnexo key={q} letra={letras.get(q)} />
                ))}
              </p>
              <p className="mt-1 text-[14px] text-tinta-3">
                Resultado de cobro: {r.etiqueta} · Retraso sobre el umbral: {r.problema_activo ? "sí" : "no"}
              </p>
            </li>
          );
        })}
        {pendientes.map((h) => (
          <li key={h} className="relative pb-6 pl-5 last:pb-0">
            <span
              aria-hidden
              className="absolute top-[7px] -left-[5px] size-[9px] rounded-doc border border-tinta-3 bg-papel"
            />
            <p className="font-mono text-[14px] text-tinta-3">
              +{h} días{ejecucion && ` · ${formatoFechaCorta(sumarDias(ejecucion, h))}`} · pendiente
            </p>
          </li>
        ))}
      </ol>
    </section>
  );
}

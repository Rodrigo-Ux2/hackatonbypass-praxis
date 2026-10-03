import { MarcaAnexo, Resultado } from "@/componentes/etiquetas";
import type { VerificacionResultado as Revision } from "@/lib/api";
import { formatoFechaCorta } from "@/lib/formato";
import { Nota } from "@/componentes/etiquetas";

const HORIZONTES = [7, 30, 60];
const DIA_MS = 86_400_000;

function sumarDias(iso: string, dias: number): string {
  return new Date(new Date(`${iso.slice(0, 10)}T00:00:00Z`).getTime() + dias * DIA_MS).toISOString();
}

/** Qué pasó después de ejecutar: revisiones a 7, 30 y 60 días simulados, con las pendientes a la vista. */
export function Seguimiento({
  revisiones,
  letras,
  ejecucion: fechaEjecucion,
  finDatos,
}: {
  revisiones: Revision[];
  letras: Map<string, string>;
  ejecucion?: string | null;
  finDatos: string;
}) {
  const porHorizonte = new Map(revisiones.map((r) => [r.horizonte_dias, r]));
  const ejecucion = revisiones[0]?.fecha_ejecucion ?? fechaEjecucion;
  const cerrada = revisiones.some((r) => r.resultado !== "en_curso");
  const pendientes = cerrada ? [] : HORIZONTES.filter((h) => !porHorizonte.has(h));

  return (
    <section aria-labelledby="seguimiento-titulo" className="mt-10 max-w-[68ch]">
      <h2 id="seguimiento-titulo" className="flex items-center gap-1 text-[16px] font-semibold text-tinta">
        Qué pasó después
        <Nota alinear="izquierda" texto="Revisión a los 7, 30 y 60 días de la ejecución, con los datos de cada fecha. Un resultado favorable no demuestra que la acción lo causó." />
      </h2>
      <p className="mt-1 text-[14px] text-tinta-2">
        {cerrada ? "Seguimiento cerrado." : `${revisiones.length} de ${HORIZONTES.length} revisiones`}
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
                Resultado: {r.etiqueta} · El problema sigue: {r.problema_activo ? "sí" : "no"}
              </p>
            </li>
          );
        })}
        {pendientes.map((h) => {
          const fecha = ejecucion ? sumarDias(ejecucion, h) : null;
          const fuera = fecha !== null && fecha.slice(0, 10) > finDatos.slice(0, 10);
          return (
            <li key={h} className="relative pb-6 pl-5 last:pb-0">
              <span
                aria-hidden
                className="absolute top-[7px] -left-[5px] size-[9px] rounded-doc border border-tinta-3 bg-papel"
              />
              <p className="font-mono text-[14px] text-tinta-3">
                +{h} días{fecha && ` · ${formatoFechaCorta(fecha)}`} ·{" "}
                {fuera ? "no observable: fuera del período del dataset" : "pendiente"}
              </p>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

import { MarcaAnexo, Nota } from "@/componentes/etiquetas";
import type { Alerta } from "@/lib/api";
import { ETIQUETA_IMPACTO, formatoNumero, formatoPesos } from "@/lib/formato";

/** Consecuencia de no actuar: el monto que el detector dejó en juego, las señales que siguen activas y los supuestos. */
export function SinActuar({
  alerta,
  peligro,
  letra,
}: {
  alerta: Alerta;
  peligro: number | null;
  letra: (queryId: string) => string | undefined;
}) {
  const { impacto } = alerta;
  const senales = alerta.metricas.filter((m) => m.umbral).slice(0, 3);
  const nota = [
    impacto.supuestos?.length ? `Supuestos: ${impacto.supuestos.join(" ")}` : "",
    impacto.tipo_impacto === "perdida_realizada" ? "" : "Es exposición estimada, no pérdida realizada.",
  ].filter(Boolean).join(" ");
  return (
    <div className="flex h-full flex-col rounded-doc border border-rechazo/25 bg-rechazo-suave p-5">
      <h3 className="flex items-center gap-2 text-[15px] font-semibold text-rechazo">
        <svg aria-hidden width="18" height="18" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.75">
          <path d="M3 5.5 8 11l3-3 6 6.5M13 14.5h4v-4" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        Si no actúas
        {nota && <Nota className="ml-auto" alinear="derecha" texto={nota} />}
      </h3>
      {impacto.monto_cop == null ? (
        <p className="mt-3 flex items-center gap-1 font-display text-[22px] font-semibold text-tinta">
          No cuantificado
          <Nota texto="El detector no estimó un monto para este caso; el riesgo se lee en las señales." />
        </p>
      ) : (
        <p className="mt-3">
          <span className="cifra block font-display text-[28px] leading-tight font-semibold tracking-[-0.02em] text-rechazo">
            {formatoPesos(impacto.monto_cop)}
          </span>
          <span className="text-[15px] text-tinta-2">
            {ETIQUETA_IMPACTO[impacto.tipo_impacto]}
            {impacto.horizonte_dias ? ` · ${impacto.horizonte_dias} días` : ""}
            {impacto.query_ids.map((q) => <MarcaAnexo key={q} letra={letra(q)} />)}
          </span>
        </p>
      )}

      {peligro != null && (
        <div className="mt-4">
          <p className="flex items-center justify-between text-[14px] text-tinta-2">
            <span className="inline-flex items-center">Probabilidad de que ocurra
              <Nota texto="Juicio del evaluador, no calibrado con resultados de la empresa." /></span>
            <span className="cifra font-semibold text-tinta">{Math.round(peligro * 100)}%</span>
          </p>
          <div className="mt-1.5 h-2 bg-papel" aria-hidden>
            <div className="h-full bg-rechazo" style={{ width: `${Math.round(peligro * 100)}%` }} />
          </div>
        </div>
      )}

      {senales.length > 0 && (
        <div className="mt-4">
          <p className="text-[14px] font-semibold text-tinta">Seguirían activas</p>
          <ul className="mt-1.5 space-y-1 text-[14px] text-tinta-2">
            {senales.map((m) => (
              <li key={`${m.nombre}:${m.query_id}`} className="first-letter:uppercase">
                {m.nombre.replaceAll("_", " ")}: <span className="cifra font-semibold text-tinta">{m.unidad === "COP" ? formatoPesos(m.valor) : `${formatoNumero(m.valor)} ${m.unidad}`}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

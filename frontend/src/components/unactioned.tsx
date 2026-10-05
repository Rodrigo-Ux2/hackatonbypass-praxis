import { AnnexMark, Note } from "@/components/labels";
import type { Alert } from "@/lib/api";
import { IMPACT_LABEL, numberFormat, currencyFormat } from "@/lib/format";
import { legible } from "@/lib/display";

/** Consequence of not acting: the amount the detector left at stake, the signals that remain active and the assumptions. */
export function Unactioned({
  alert,
  danger,
  letter,
}: {
  alert: Alert;
  danger: number | null;
  letter: (queryId: string) => string | undefined;
}) {
  const { impact } = alert;
  const signals = alert.metrics.filter((m) => m.threshold).slice(0, 3);
  const note = [
    impact.assumptions?.length ? `Supuestos: ${impact.assumptions.join(" ")}` : "",
    impact.impact_type === "realized_loss" ? "" : "Es exposición estimada, no pérdida realizada.",
  ].filter(Boolean).join(" ");
  return (
    <div className="flex h-full flex-col rounded-doc border border-rejection/25 bg-rejection-soft p-5">
      <h3 className="flex items-center gap-2 text-[15px] font-semibold text-rejection">
        <svg aria-hidden width="18" height="18" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.75">
          <path d="M3 5.5 8 11l3-3 6 6.5M13 14.5h4v-4" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        Si no actúas
        {note && <Note className="ml-auto" align="right" text={note} />}
      </h3>
      {impact.amount_cop == null ? (
        <p className="mt-3 flex items-center gap-1 font-display text-[22px] font-semibold text-ink">
          No cuantificado
          <Note text="El detector no estimó un monto para este caso; el riesgo se lee en las señales." />
        </p>
      ) : (
        <p className="mt-3">
          <span className="figure block font-display text-[28px] leading-tight font-semibold tracking-[-0.02em] text-rejection">
            {currencyFormat(impact.amount_cop)}
          </span>
          <span className="text-[15px] text-ink-2">
            {IMPACT_LABEL[impact.impact_type]}
            {impact.horizon_days ? ` · ${impact.horizon_days} días` : ""}
            {impact.query_ids.map((q) => <AnnexMark key={q} letter={letter(q)} />)}
          </span>
        </p>
      )}

      {danger != null && (
        <div className="mt-4">
          <p className="flex items-center justify-between text-[14px] text-ink-2">
            <span className="inline-flex items-center">Probabilidad de que ocurra
              <Note text="Juicio del evaluador, no calibrado con resultados de la empresa." /></span>
            <span className="figure font-semibold text-ink">{Math.round(danger * 100)}%</span>
          </p>
          <div className="mt-1.5 h-2 bg-paper" aria-hidden>
            <div className="h-full bg-rejection" style={{ width: `${Math.round(danger * 100)}%` }} />
          </div>
        </div>
      )}

      {signals.length > 0 && (
        <div className="mt-4">
          <p className="text-[14px] font-semibold text-ink">Seguirían activas</p>
          <ul className="mt-1.5 space-y-1 text-[14px] text-ink-2">
            {signals.map((m) => (
              <li key={`${m.name}:${m.query_id}`} className="first-letter:uppercase">
                {legible(m.name)}: <span className="figure font-semibold text-ink">{m.unit === "COP" ? currencyFormat(m.value) : `${numberFormat(m.value)} ${legible(m.unit)}`}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

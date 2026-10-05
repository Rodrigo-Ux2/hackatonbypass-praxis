"use client";

import { useState, useTransition, type ReactNode } from "react";

import { decide } from "@/app/actions";
import { AnnexMark, Note } from "@/components/labels";
import type { components } from "@/lib/api-types";
import { currencyFormat, REJECTION_REASONS } from "@/lib/format";
import { legible } from "@/lib/display";

type Alternative = components["schemas"]["Alternative"];
type OptionsEvaluation = components["schemas"]["OptionsEvaluation"];

const MIN_REASON = 10;

type RejectionCategory = keyof typeof REJECTION_REASONS;

function Meter({ name, value, tone }: { name: string; value: number; tone: "success" | "rejection" }) {
  const percentage = Math.round(value * 100);
  return (
    <div>
      <p className="flex justify-between text-[14px] text-ink-2">
        <span>{name}</span>
        <span className="figure font-semibold text-ink">{percentage}%</span>
      </p>
      <div className="mt-1 h-2 bg-line-soft" aria-hidden>
        <div className={`h-full ${tone === "success" ? "bg-success" : "bg-rejection"}`} style={{ width: `${percentage}%` }} />
      </div>
    </div>
  );
}

/** Consequence of approving the chosen option: expected impact, evaluator's judgment, steps, risks and consequences. */
function WhatIfApprove({ alt, judgment, supplier, unactionedAmount, letters }: {
  alt: Alternative;
  judgment: OptionsEvaluation["options"][number] | undefined;
  supplier: string | undefined;
  unactionedAmount: number | null;
  letters: Record<string, string>;
}) {
  const expected = alt.expected_impact.amount_cop ?? null;
  const scale = Math.max(expected ?? 0, unactionedAmount ?? 0) || 1;
  return (
    <div key={alt.action_id} className="appear flex h-full flex-col rounded-doc border border-success/25 bg-success-soft p-5">
      <h3 className="flex items-center gap-2 text-[15px] font-semibold text-success">
        <svg aria-hidden width="18" height="18" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.75">
          <path d="m5 10.5 3.2 3L15 6.5" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        Si apruebas
        <Note className="ml-auto" align="right" text={`Escenario condicional, no resultado garantizado.${alt.expected_impact.assumptions?.length ? ` Supuestos: ${alt.expected_impact.assumptions.join(" ")}` : ""} Responsable: ${alt.owner}; autorizada por ${alt.allowed_by}.`} />
      </h3>
      <p className="mt-1 text-[15px] font-semibold text-ink">{alt.description}</p>
      {expected == null ? (
        <p className="mt-3 flex items-center gap-1 font-display text-[22px] font-semibold text-ink">
          No cuantificado
          <Note text="La opción no trae un monto esperado; decida por pasos y riesgos." />
        </p>
      ) : (
        <p className="mt-3">
          <span className="figure block font-display text-[28px] leading-tight font-semibold tracking-[-0.02em] text-success">
            {currencyFormat(expected)}
          </span>
          <span className="text-[15px] text-ink-2">
            esperado{alt.expected_impact.horizon_days ? ` · ${alt.expected_impact.horizon_days} días` : ""}
            {alt.expected_impact.query_ids.map((q) => <AnnexMark key={q} letter={letters[q]} />)}
          </span>
        </p>
      )}

      {expected != null && unactionedAmount != null && (
        <div className="mt-4 space-y-1.5" role="img"
          aria-label={`En juego sin actuar ${currencyFormat(unactionedAmount)}; impacto esperado de la opción ${currencyFormat(expected)}.`}>
          <div className="flex items-center gap-2">
            <span className="w-20 shrink-0 text-[12px] text-ink-3">Sin actuar</span>
            <span className="h-2.5 flex-1"><span className="block h-full bg-rejection" style={{ width: `${(unactionedAmount / scale) * 100}%` }} /></span>
          </div>
          <div className="flex items-center gap-2">
            <span className="w-20 shrink-0 text-[12px] text-ink-3">Esperado</span>
            <span className="h-2.5 flex-1"><span className="block h-full bg-success" style={{ width: `${(expected / scale) * 100}%` }} /></span>
          </div>
        </div>
      )}

      {judgment && (
        <div className="mt-4 space-y-2.5">
          <Meter name="Éxito" value={judgment.success_probability} tone="success" />
          <Meter name="Riesgo material" value={judgment.risk_probability} tone="rejection" />
          <p className="flex items-center gap-1 text-[13px] text-ink-3">
            {supplier === "jev" ? "JEV" : "Evaluador de respaldo"}
            <Note text="Probabilidades no calibradas con resultados de la empresa." />
          </p>
        </div>
      )}

      {Object.keys(alt.consequences ?? {}).length > 0 && (
        <dl className="mt-4 space-y-1.5 text-[14px]">
          {Object.entries(alt.consequences ?? {}).map(([key, text]) => (
            <div key={key}>
              <dt className="font-semibold text-ink first-letter:uppercase">{legible(key)}</dt>
              <dd className="text-ink-2">{text}</dd>
            </div>
          ))}
        </dl>
      )}

      {(alt.steps ?? []).length > 0 && (
        <div className="mt-4">
          <p className="text-[14px] font-semibold text-ink">Pasos</p>
          <ol className="mt-1.5 space-y-1.5 text-[14px] text-ink-2">
            {(alt.steps ?? []).map((step, i) => (
              <li key={step.step_id} className="flex gap-2">
                <span className="figure grid size-5 shrink-0 place-items-center rounded-doc bg-paper text-[12px] font-semibold text-ink">{i + 1}</span>
                <span><span className="font-semibold text-ink">{step.owner}:</span> {step.description}</span>
              </li>
            ))}
          </ol>
        </div>
      )}

      {(alt.risks.length > 0 || (alt.constraints ?? []).length > 0) && (
        <div className="mt-4">
          <p className="text-[14px] font-semibold text-ink">Riesgos</p>
          <ul className="mt-1.5 list-disc space-y-1 pl-4 text-[14px] text-ink-2">
            {alt.risks.map((r) => <li key={r}>{r}</li>)}
            {(alt.constraints ?? []).map((r) => <li key={r}>{r}</li>)}
          </ul>
        </div>
      )}

      <div className="mt-auto pt-4 text-[13px] text-ink-3">
        {typeof alt.parameters?.note === "string" && <p>Indicaciones guardadas: {alt.parameters.note || "sin indicaciones adicionales"}</p>}
        {typeof alt.parameters?.term_days === "number" && <p>Plazo guardado: {alt.parameters.term_days} días</p>}
        {alt.parameters?.offer != null && (
          <pre className="mt-2 overflow-x-auto rounded-doc bg-paper p-2 text-[12px] whitespace-pre-wrap text-ink-2">
            Oferta guardada: {JSON.stringify(alt.parameters.offer, null, 2)}
          </pre>
        )}
      </div>
    </div>
  );
}

/**
 * Options, consequences and verdict. The human compares not acting with each option and, if the case is open,
 * approves an alternative, edits it or rejects with a mandatory reason.
 */
export function Verdict({
  alertId,
  alternatives,
  recommended,
  letters,
  version,
  evaluation = null,
  unactioned,
  unactionedAmount,
  editable,
}: {
  alertId: string;
  alternatives: Alternative[];
  recommended: string;
  letters: Record<string, string>;
  version: number;
  evaluation?: OptionsEvaluation | null;
  unactioned: ReactNode;
  unactionedAmount: number | null;
  editable: boolean;
}) {
  const [action, setAction] = useState(recommended);
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");
  const [category, setCategory] = useState<RejectionCategory | "">("");
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [note, setNote] = useState("");
  const [term, setTerm] = useState(2);
  const [pending, start] = useTransition();
  // ponytail: fixed user until Platform adds roles; the API already requires user and role.
  const signer = { user: "cfo", role: "management" };
  const chosen = alternatives.find((a) => a.action_id === action) ?? alternatives[0];

  const send = (decision: "approve" | "reject" | "edit") =>
    start(async () => {
      const result = await decide(
        alertId,
        decision === "reject"
          ? { decision, reason: reason.trim(), category_reason: category || null, package_version: version, ...signer }
          : { decision, action_id: action, package_version: version, ...signer,
              ...(decision === "edit" ? { parameters: {
                ...chosen.parameters, note, term_days: term,
              } } : {}),
            },
      );
      setError(result.ok ? null : result.message);
      if (result.ok) setEditing(false);
    });

  const validReason = reason.trim().length >= MIN_REASON && category !== "";
  const openTraceability = () => {
    const evidence = document.getElementById("evidence");
    if (evidence instanceof HTMLDetailsElement) evidence.open = true;
    evidence?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  return (
    <>
      <section aria-labelledby="opciones-titulo" className="border-t border-line-soft px-5 py-6 sm:px-8">
        <h2 id="opciones-titulo" className="flex items-center gap-3 text-[18px] font-semibold text-ink">
          <span aria-hidden className="figure grid size-7 place-items-center rounded-doc bg-navy-soft text-[14px] text-navy">2</span>
          Elige una opción
          {editable && <span className="rounded-doc border border-line px-1.5 text-[12px] font-normal text-ink-3">v{version}</span>}
        </h2>
        {!editable && <p className="mt-1 text-[14px] text-ink-2">Solo consulta: el expediente no está abierto a decisión.</p>}
        <fieldset className="mt-4" disabled={pending}>
          <legend className="sr-only">Opción a comparar{editable ? " y ejecutar en borrador" : ""}</legend>
          <div className={`grid gap-2.5 ${alternatives.length > 1 ? "sm:grid-cols-2" : ""} ${alternatives.length > 2 ? "xl:grid-cols-3" : ""}`}>
            {alternatives.map((alt) => {
              const judgment = evaluation?.options.find((o) => o.action_id === alt.action_id);
              return (
                <label
                  key={alt.action_id}
                  className="flex cursor-pointer gap-3 rounded-doc border border-line bg-paper p-4 transition-[border-color,box-shadow] duration-150 ease-[var(--ease-exit)] hover:border-ink-3 has-[:checked]:border-primary has-[:checked]:shadow-[0_0_0_1px_var(--primary)] has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-navy"
                >
                  <input
                    type="radio"
                    name="action"
                    value={alt.action_id}
                    checked={action === alt.action_id}
                    onChange={() => { setAction(alt.action_id); setEditing(false); }}
                    className="mt-1 size-4 shrink-0 accent-[var(--navy)] focus-visible:outline-none"
                  />
                  <span className="min-w-0">
                    {alt.action_id === recommended && (
                      <span className="mb-1.5 inline-flex items-center gap-1 rounded-doc bg-navy-soft px-1.5 py-px text-[12px] font-semibold text-navy">
                        <svg aria-hidden width="12" height="12" viewBox="0 0 20 20" fill="currentColor"><path d="m10 2 2.4 5.2 5.6.6-4.2 3.8 1.2 5.6L10 14.4l-5 2.8 1.2-5.6L2 7.8l5.6-.6z" /></svg>
                        Recomendada
                      </span>
                    )}
                    <span className="block text-[15px] leading-snug font-semibold text-ink">{alt.description}</span>
                    <span className="mt-2 flex flex-wrap items-baseline gap-x-3 gap-y-1 text-[13px] text-ink-2">
                      <span className="figure font-semibold text-ink">{currencyFormat(alt.expected_impact.amount_cop)}</span>
                      {judgment && <span>éxito {Math.round(judgment.success_probability * 100)}% · riesgo {Math.round(judgment.risk_probability * 100)}%</span>}
                    </span>
                  </span>
                </label>
              );
            })}
          </div>
        </fieldset>
      </section>

      <section aria-labelledby="consecuencias-titulo" className="border-t border-line-soft px-5 py-6 sm:px-8">
        <h2 id="consecuencias-titulo" className="flex items-center gap-3 text-[18px] font-semibold text-ink">
          <span aria-hidden className="figure grid size-7 place-items-center rounded-doc bg-navy-soft text-[14px] text-navy">3</span>
          Consecuencias
        </h2>
        <div aria-live="polite" className="mt-4 grid gap-4 md:grid-cols-2">
          {unactioned}
          <WhatIfApprove alt={chosen} judgment={evaluation?.options.find((o) => o.action_id === chosen.action_id)}
            supplier={evaluation?.supplier} unactionedAmount={unactionedAmount} letters={letters} />
        </div>
      </section>

      {editable && (
        <section aria-label="Dictamen" className="sticky bottom-0 z-10 border-t border-line bg-paper/95 px-5 py-4 backdrop-blur-sm sm:px-8 lg:rounded-b-doc">
          {editing && (
            <div className="mb-4 space-y-3">
              <p className="text-[14px] text-ink-2">Guardar crea la versión {version + 1}.</p>
              <label className="block text-[15px] font-semibold">Indicaciones para el responsable
                <textarea value={note} maxLength={1000} onChange={(e) => setNote(e.target.value)}
                  className="mt-1 block w-full rounded-doc border border-line p-2 font-normal" rows={3} />
              </label>
              <label className="block text-[15px] font-semibold">Plazo de seguimiento en días
                <input type="number" min={1} max={30} value={term} onChange={(e) => setTerm(Number(e.target.value))}
                  className="ml-3 w-20 rounded-doc border border-line p-2 font-normal" />
              </label>
              <div className="flex flex-wrap gap-2">
                <button type="button" disabled={pending || !Number.isInteger(term) || term < 1 || term > 30}
                  onClick={() => send("edit")} className="min-h-11 rounded-doc bg-navy px-5 font-semibold text-paper hover:bg-navy-2 disabled:opacity-60">
                  {pending ? "Guardando…" : "Guardar nueva versión"}
                </button>
                <button type="button" onClick={() => setEditing(false)} className="min-h-11 rounded-doc px-4 text-ink-2 hover:bg-desk">Cancelar edición</button>
              </div>
            </div>
          )}

          {rejecting && (
            <div className="mb-4">
              <label htmlFor="categoria-rejection" className="block text-[15px] font-semibold">¿Por qué se rechaza?</label>
              <select id="categoria-rejection" value={category} onChange={(e) => setCategory(e.target.value as RejectionCategory | "")}
                className="mt-2 mb-3 w-full max-w-[65ch] rounded-doc border border-line bg-paper px-3 py-2 text-[16px] focus-visible:border-navy">
                <option value="" disabled>Elija una opción</option>
                {Object.entries(REJECTION_REASONS).map(([value, text]) => <option key={value} value={value}>{text}</option>)}
              </select>
              <label htmlFor="reason" className="block text-[15px] font-semibold">Explique el motivo</label>
              <p id="motivo-ayuda" className="text-[14px] text-ink-3">Los agentes lo tendrán en cuenta en casos parecidos.</p>
              <textarea
                id="reason"
                rows={3}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                aria-describedby="motivo-ayuda"
                aria-invalid={reason.length > 0 && !validReason}
                className="mt-2 w-full max-w-[65ch] rounded-doc border border-line bg-paper px-3 py-2 text-[16px] focus-visible:border-navy"
              />
              {reason.length > 0 && reason.trim().length < MIN_REASON && (
                <p className="text-[14px] text-rejection">Escriba al menos una frase ({MIN_REASON} caracteres).</p>
              )}
            </div>
          )}

          <div className="flex flex-wrap items-center gap-2.5">
            {!rejecting ? (
              <>
                <button
                  type="button"
                  disabled={editing || pending}
                  onClick={() => send("approve")}
                  className="min-h-11 rounded-doc bg-navy px-6 text-[16px] font-semibold text-paper transition-[background-color,transform] duration-150 ease-[var(--ease-exit)] hover:bg-navy-2 active:scale-[0.98] disabled:opacity-60"
                >
                  {pending ? "Registrando…" : "Aprobar borrador"}
                </button>
                <Note align="left" text="Aprobar genera los borradores del plan y no concede excepciones de otras autoridades." />
                {(chosen.steps?.length ?? 0) > 0 && !editing && (
                  <button type="button" onClick={() => {
                    const p = chosen.parameters;
                    setNote(typeof p?.note === "string" ? p.note : "");
                    setTerm(typeof p?.term_days === "number" ? p.term_days : 2);
                    setEditing(true);
                  }} className="min-h-11 rounded-doc border border-line px-5 text-[16px] text-ink hover:border-ink-3">
                    Editar
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => { setRejecting(true); setEditing(false); }}
                  className="min-h-11 rounded-doc border border-rejection/40 px-5 text-[16px] text-rejection hover:border-rejection hover:bg-rejection-soft"
                >
                  Rechazar
                </button>
              </>
            ) : (
              <>
                <button
                  type="button"
                  disabled={!validReason || pending}
                  onClick={() => send("reject")}
                  className="min-h-11 rounded-doc bg-rejection px-6 text-[16px] font-semibold text-paper active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {pending ? "Registrando…" : "Confirmar rechazo"}
                </button>
                <button type="button" onClick={() => setRejecting(false)} className="min-h-11 rounded-doc px-4 text-[16px] text-ink-2 hover:bg-desk">
                  Volver
                </button>
              </>
            )}
            <button type="button" onClick={openTraceability} className="min-h-11 px-2 text-[15px] text-ink underline sm:ml-auto">
              Ver trazabilidad
            </button>
          </div>
          {error && <p role="alert" className="mt-2 text-[15px] text-rejection">{error}</p>}
        </section>
      )}
    </>
  );
}

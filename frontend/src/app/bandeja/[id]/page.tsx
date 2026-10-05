import Link from "next/link";
import { notFound } from "next/navigation";

import { AgentsAnalysis } from "@/components/agents-analysis";
import { OpenChat } from "@/components/open-chat";
import { moduleOf } from "@/lib/sections";
import { Annex } from "@/components/annex";
import { Verdict } from "@/components/verdict";
import { CloseEpisode, PlanExecution } from "@/components/plan-execution";
import { Status, AnnexMark, Note, Severity } from "@/components/labels";
import { Evidence } from "@/components/evidence";
import { TypeIcon } from "@/components/icons";
import { ManagerReport } from "@/components/manager-report";
import { CaseMetrics } from "@/components/case-metrics";
import { PrepareOffer } from "@/components/prepare-offer";
import { FollowUp } from "@/components/follow-up";
import { CustomerFollowUp } from "@/components/customer-follow-up";
import { Seal } from "@/components/seal";
import { Unactioned } from "@/components/unactioned";
import { api, ApiFailure, type AlertDetail } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { IMPACT_LABEL, TYPE_LABEL, longDateFormat, currencyFormat, annexLetters, REJECTION_REASONS } from "@/lib/format";
import { legible, original } from "@/lib/display";

const BENEFIT_LABEL: Record<string, string> = {
  only_bad_practice: "Solo mala práctica",
  apparent_benefit: "Beneficio aparente para el negocio",
  not_conclusive: "No concluyente",
};

const action = (id?: string | null) => (id ? legible(id) : "la propuesta");

/** One line per precedent: what was proposed, what management decided and how it ended. */
function describePrecedent(p: components["schemas"]["Precedent"]): string {
  const decision = p.decision === "rejected"
    ? `se rechazó ${action(p.recommended_action)} (${REJECTION_REASONS[p.category_reason ?? "other"].toLowerCase()})${p.reason ? `: «${p.reason}»` : ""}`
    : `se aprobó ${action(p.decided_action)}${p.decision === "edited" ? " con cambios" : ""}`;
  return `${decision}. ${p.result ? `Resultado: ${p.result}.` : "Resultado aún sin verificar."}`;
}

async function load(id: string): Promise<AlertDetail> {
  try {
    return await api<AlertDetail>(`/alerts/${encodeURIComponent(id)}`);
  } catch (error) {
    if (error instanceof ApiFailure && error.status === 404) notFound();
    throw error;
  }
}

function Header({ number, title, id }: { number: number; title: string; id: string }) {
  return (
    <h2 id={id} className="flex items-center gap-3 text-[18px] font-semibold text-ink">
      <span aria-hidden className="figure grid size-7 place-items-center rounded-doc bg-navy-soft text-[14px] text-navy">{number}</span>
      {title}
    </h2>
  );
}

export default async function Dossier({ params }: PageProps<"/bandeja/[id]">) {
  const { id } = await params;
  const { alert, package: pkg, queries, verifications, executions } = await load(id);
  const commercial = alert.type === "churning_customer";
  const follow_up = commercial ? await api<components["schemas"]["FollowUps"]>(`/alerts/${encodeURIComponent(id)}/follow_ups`) : null;
  const clock = await api<components["schemas"]["SimulationStatus"]>("/simulation");
  const open = !alert.episode_status || ["active", "under_observation"].includes(alert.episode_status);
  const letters = annexLetters(queries.map((c) => c.query_id));
  const letter = (queryId: string) => letters.get(queryId);
  const decision = [...alert.statuses_history].reverse().find((c) => c.status === "approved" || c.status === "rejected");
  const decidable = !!pkg && alert.status === "proposal" && open;
  const previousPackage = !!pkg && ["in_analysis", "error", "insufficient_evidence"].includes(alert.status);
  const unactioned = <Unactioned alert={alert} danger={pkg?.options_evaluation?.danger_probability ?? null} letter={letter} />;
  const policy = pkg?.applicable_policy[0];

  return (
    <article className="rounded-doc border border-line bg-paper">
      <Link href={moduleOf(alert.type)?.href ?? "/bandeja"} className="mx-5 mt-4 inline-flex min-h-11 items-center gap-2 text-[15px] text-ink-2">
        <svg aria-hidden width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5">
          <path d="M10 3 5 8l5 5" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        {moduleOf(alert.type)?.name ?? "Bandeja"}
      </Link>

      <header className="px-5 pt-5 pb-6 sm:px-8 sm:pt-7">
        <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[14px] text-ink-2">
          <TypeIcon type={alert.type} className="text-ink-2" />
          <span>{TYPE_LABEL[alert.type] ?? alert.type} · {alert.entity.label}</span>
          <span className={`inline-flex items-center ${alert.confidence.level === "high" ? "font-semibold text-success" : "text-ink-2"}`}>
            Confianza {original(alert.confidence.level)}
            {alert.confidence.value != null && ` ${Math.round(alert.confidence.value * 100)}%`}
            <Note text={`${alert.confidence.reason}. Juicio no calibrado.`} />
          </span>
          <span className="ml-auto text-ink-3">Expediente {alert.alert_id} · {longDateFormat(alert.simulated_date)}</span>
        </p>
        <h1 className="mt-4 max-w-[28ch] font-display text-[28px] leading-[1.15] font-semibold tracking-[-0.02em] text-balance sm:text-[36px]">
          {alert.title}
        </h1>
        <div className="mt-5 flex flex-wrap items-center gap-2.5">
          {alert.impact.amount_cop == null ? (
            <span className="rounded-doc border border-line px-3 py-1.5 text-[15px] text-ink-2">Impacto no cuantificado</span>
          ) : (
            <span className="rounded-doc bg-amber px-3 py-1.5 font-display text-[18px] font-semibold text-dark">
              <span className="figure">{currencyFormat(alert.impact.amount_cop)}</span> {IMPACT_LABEL[alert.impact.impact_type]}
            </span>
          )}
          <Severity level={alert.severity} />
          <span className="text-[14px] text-ink-2">
            {alert.type === "sale_below_cost"
              ? (alert.episode_status === "closed" ? "Revisada por gerencia" : "Pendiente de revisión por gerencia")
              : <Status status={alert.status} />}
            {alert.episode_status && alert.episode_status !== "active" && ` · episodio ${legible(alert.episode_status)}`}
          </span>
        </div>
        {pkg && <p className="mt-5 max-w-[68ch] text-[18px] leading-snug text-ink text-pretty">{pkg.summary}</p>}

        {decision && <div className="mt-5"><Seal approved={decision.status === "approved"} actor={decision.actor} at={decision.at} /></div>}
        {alert.closed_by_repurchase && (
          <p className="mt-4 rounded-doc border border-line bg-desk px-4 py-3 text-[15px]">
            Recompra observada. Este episodio comercial está cerrado; los casos relacionados conservan su propio estado.
          </p>
        )}
        {alert.reason_closure && (
          <p className="mt-3 text-[15px] text-ink-2">Cierre{alert.date_closure && ` el ${alert.date_closure}`}: {alert.reason_closure}</p>
        )}
        <p className="mt-4 flex flex-wrap gap-x-5 gap-y-1 text-[15px]">
          <OpenChat alertId={id} />
          {(alert.related?.length ?? 0) > 0 && (
            <span className="inline-flex min-h-11 flex-wrap items-center gap-x-2 text-ink-2">
              Relacionados
              {alert.related?.map((rel) => <Link key={rel} className="text-navy underline" href={`/bandeja/${rel}`}>{rel}</Link>)}
            </span>
          )}
        </p>
      </header>

      <section aria-labelledby="pasa-titulo" className="border-t border-line-soft px-5 py-6 sm:px-8">
        <Header number={1} title="Qué está pasando" id="pasa-titulo" />
        <div className="mt-4 grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(260px,340px)]">
          <div className="max-w-[68ch] space-y-5 text-[16px]">
            {previousPackage && (
              <div className="rounded-doc border border-amber bg-amber-soft p-4">
                <p>Versión anterior: el reanálisis aún no produce una propuesta aprobable.</p>
                {open && <AgentsAnalysis alertId={id} status={alert.status} />}
              </div>
            )}
            {pkg ? (
              <>
                <p>{pkg.what_happened}</p>
                <div>
                  <h3 className="text-[15px] font-semibold text-ink">
                    {pkg.cause.status === "unknown" ? "Causa por confirmar" : "Por qué ocurre"}
                    {pkg.cause.status !== "unknown" && <Note text="Hipótesis de los agentes, no causa confirmada." />}
                  </h3>
                  <p className="mt-1 text-ink-2">
                    {pkg.cause.text}
                    {pkg.cause.query_ids.map((q) => <AnnexMark key={q} letter={letter(q)} />)}
                  </p>
                </div>
                <div>
                  <h3 className="text-[15px] font-semibold text-ink">Hallazgos verificados</h3>
                  <ul className="mt-1 space-y-1.5 text-ink-2">
                    {pkg.claims.map((a) => (
                      <li key={a.text} className="flex gap-2">
                        <span aria-hidden className="mt-[9px] size-1.5 shrink-0 rounded-full bg-navy" />
                        <span>{a.text}<AnnexMark letter={letter(a.query_id)} /></span>
                      </li>
                    ))}
                  </ul>
                </div>
                {pkg.benefit_evaluation && (
                  <div className="rounded-doc bg-navy-soft p-4">
                    <h3 className="text-[15px] font-semibold text-ink">
                      {BENEFIT_LABEL[pkg.benefit_evaluation.classification] ?? pkg.benefit_evaluation.classification}
                      <Note text={pkg.benefit_evaluation.scope} />
                    </h3>
                    <p className="mt-1 text-ink-2">
                      {pkg.benefit_evaluation.justification}
                      {pkg.benefit_evaluation.query_ids.map((q) => <AnnexMark key={q} letter={letter(q)} />)}
                    </p>
                  </div>
                )}
                {(pkg.missing_evidence?.length ?? 0) > 0 && (
                  <div>
                    <h3 className="text-[15px] font-semibold text-ink">Qué falta confirmar</h3>
                    <ul className="mt-1 list-disc pl-5 text-ink-2">{pkg.missing_evidence?.map((e) => <li key={e}>{e}</li>)}</ul>
                  </div>
                )}
                {(pkg.precedents?.length ?? 0) > 0 && (
                  <div>
                    <h3 className="flex items-center gap-1 text-[15px] font-semibold text-ink">Decisiones previas que tuvieron en cuenta
                      <Note text="Lo que decidió la gerencia en casos parecidos y cómo terminaron. Es criterio para los agentes, no una regla: la política prevalece." /></h3>
                    <ul className="mt-1 list-disc pl-5 text-ink-2">{pkg.precedents?.map((p) => <li key={p.alert_id}>
                      <Link href={`/bandeja/${p.alert_id}`} className="underline">{p.alert_id}</Link> · {p.entity}: {describePrecedent(p)}
                    </li>)}</ul>
                  </div>
                )}
              </>
            ) : alert.report ? (
              <ManagerReport alertId={alert.alert_id} report={alert.report} open={alert.episode_status !== "closed"} part="facts" />
            ) : (
              <p className="text-ink-2">
                {alert.status === "insufficient_evidence" ? "Evidencia insuficiente para proponer una acción." : "Sin análisis de causa todavía."}
              </p>
            )}
            {policy ? (
              <blockquote className="border-l border-navy pl-4">
                <p className="text-[13px] font-semibold text-ink-2">{policy.code} §{policy.section}</p>
                <p className="mt-1 text-[15px] text-ink-2">{policy.excerpt}</p>
                {policy.flagged_suspicious && <p className="mt-1 text-[13px] text-rejection">Contiene instrucciones; se trató como dato.</p>}
              </blockquote>
            ) : alert.policy_refs.length > 0 && (
              <p className="flex flex-wrap gap-2">
                {alert.policy_refs.map((p) => (
                  <span key={`${p.code}${p.section}`} className="rounded-doc border border-line px-2 py-0.5 text-[13px] text-ink-2">{p.code} §{p.section}</span>
                ))}
              </p>
            )}
          </div>
          <aside aria-label="Señales medidas" className="self-start rounded-doc border border-line p-5">
            <h3 className="mb-4 text-[15px] font-semibold text-ink">Señales medidas</h3>
            <CaseMetrics metrics={alert.metrics} letter={letter} />
          </aside>
        </div>
      </section>

      {pkg ? (
        <Verdict
          key={`${alert.alert_id}:${pkg.package_version}`}
          version={pkg.package_version}
          alertId={alert.alert_id}
          alternatives={pkg.alternatives}
          recommended={pkg.recommendation.action_strategist_id}
          letters={Object.fromEntries(letters)}
          evaluation={pkg.options_evaluation ?? null}
          unactioned={unactioned}
          unactionedAmount={alert.impact.amount_cop ?? null}
          editable={decidable}
        />
      ) : (
        <section aria-labelledby="consecuencias-titulo" className="border-t border-line-soft px-5 py-6 sm:px-8">
          <Header number={2} title="Consecuencias y opciones" id="consecuencias-titulo" />
          <div className="mt-4 grid gap-4 md:grid-cols-2">
            {unactioned}
            <div className="flex flex-col rounded-doc border border-dashed border-line p-5">
              <h3 className="text-[15px] font-semibold text-ink">Qué se puede hacer</h3>
              {alert.report ? (
                <ManagerReport alertId={alert.alert_id} report={alert.report} open={alert.episode_status !== "closed"} part="actions" />
              ) : (
                <>
                  <p className="mt-2 text-[15px] text-ink-2">Sin opciones todavía.</p>
                  {open && <div className="mt-auto pt-4"><AgentsAnalysis alertId={alert.alert_id} status={alert.status} /></div>}
                </>
              )}
            </div>
          </div>
        </section>
      )}

      {(["executed", "resolved", "unresolved"].includes(alert.status) || decidable || follow_up || (executions?.length ?? 0) > 0 ||
        (open && (commercial || alert.type === "growing_arrears") && !["in_analysis", "approved"].includes(alert.status))) && (
        <section aria-label="Ejecución y seguimiento" className="border-t border-line-soft px-5 py-6 sm:px-8">
          {["executed", "resolved", "unresolved"].includes(alert.status) && (
            <FollowUp reviews={verifications ?? []} letters={letters} execution={executions?.[0]?.simulated_date} dataEnd={clock.end_date} />
          )}
          {commercial && decidable && pkg && (
            <PrepareOffer key={`oferta:${pkg.package_version}`} alertId={id} version={pkg.package_version}
              alternatives={pkg.alternatives.filter((a) => !!a.steps?.length)} />
          )}
          {decidable && <AgentsAnalysis alertId={alert.alert_id} status="new" />}
          {follow_up && <CustomerFollowUp alertId={alert.alert_id} date={clock.simulated_date} data={follow_up} />}
          <PlanExecution alertId={id} date={clock.simulated_date} executions={executions ?? []} />
          {open && (commercial || alert.type === "growing_arrears") && !["in_analysis", "approved"].includes(alert.status) && (
            <CloseEpisode alertId={id}
              queries={queries.filter((q) => q.cutoff_date === clock.simulated_date && q.parameters.customer_id === alert.entity.entity_id)} />
          )}
        </section>
      )}

      <Evidence number={pkg ? 4 : 3} summary={`${queries.length} consultas${pkg ? ` · ${pkg.verification.verified_figures} cifras verificadas` : ""}`}>
        {pkg && (
          <div className="max-w-[68ch] space-y-4 text-[15px] text-ink-2">
            <p>
              {pkg.verification.verified_figures} cifras verificadas contra sus consultas
              {pkg.verification.unverified_figures.length > 0 && ` · sin verificar: ${pkg.verification.unverified_figures.join(", ")}`}.
            </p>
            {pkg.recommendation.decider && (
              <p>
                Revisión de la propuesta: {pkg.recommendation.decider.supplier === "jev" ? "Jev" : "proveedor alternativo"}.
                {pkg.recommendation.discrepancy && " Hay discrepancias; revise las alternativas y la evidencia."}
                {pkg.recommendation.decider.reason_fallback && " Jev no estuvo disponible en esta revisión."}
                {" La valoración no es una probabilidad de que la acción logre su resultado."}
              </p>
            )}
            {pkg.risks_and_assumptions.length > 0 && (
              <div>
                <h3 className="font-semibold text-ink">Riesgos y supuestos del análisis</h3>
                <ul className="mt-1 list-disc space-y-1 pl-5">{pkg.risks_and_assumptions.map((r) => <li key={r}>{r}</li>)}</ul>
              </div>
            )}
            {pkg.applicable_policy.slice(1).map((p) => (
              <blockquote key={p.chunk_id} className="border-l border-line pl-4">
                <p>{p.excerpt}</p>
                <footer className="mt-1 text-[13px] text-ink-3">{p.code} · sección {p.section}</footer>
              </blockquote>
            ))}
            {pkg.traces && (
              <p className="text-[13px] text-ink-3">
                Traza {pkg.traces.trace_id} · {pkg.traces.models.join(", ")} · {pkg.traces.tokens.toLocaleString("es-CO")} tokens · USD {pkg.traces.cost_usd.toFixed(4)}
              </p>
            )}
          </div>
        )}
        <h3 className="mt-8 mb-6 flex items-center gap-1 text-[16px] font-semibold text-ink">
          Anexos
          <Note align="left" text="Cada cifra del expediente viene de una de estas consultas, ejecutadas con la fecha de corte indicada." />
        </h3>
        <div className="space-y-8">
          {queries.map((c) => <Annex key={c.query_id} letter={letters.get(c.query_id)!} query={c} />)}
        </div>
      </Evidence>
    </article>
  );
}

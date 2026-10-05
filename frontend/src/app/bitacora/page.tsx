import Link from "next/link";
import type { ReactNode } from "react";

import { ControlHeader } from "@/components/control";
import { api, type Log } from "@/lib/api";
import { count, dateTimeFormat } from "@/lib/format";
import { legible, original, originalValue } from "@/lib/display";

const EVENT_TYPE: Record<string, string> = {
  ai_usage: "Consumo de IA registrado",
  status_change: "Cambio de estado",
  human_decision: "Decisión humana",
  advanced_clock: "Corte de datos actualizado",
  restarted_simulation: "Estado reiniciado",
  simulated_offer: "Oferta preparada",
  simulated_pricing: "Precio evaluado",
  generated_package: "Propuesta de los agentes",
  insufficient_evidence: "Evidencia insuficiente",
  agent_error: "Error de los agentes",
  decider_unavailable: "Decisor sin respuesta",
  executed_action: "Acción ejecutada en borrador",
  blocked_action: "Acción bloqueada por guardrails",
  memorized_rejection: "Motivo de rechazo guardado",
};

const stroke = { fill: "none", stroke: "currentColor", strokeWidth: 1.6, strokeLinecap: "round", strokeLinejoin: "round" } as const;

/** Tone and icon per event family: decisions in navy, problems in red, executions in green. */
const STYLE: Record<string, { tone: string; icon: ReactNode }> = {
  human_decision: { tone: "bg-navy text-paper", icon: <path d="m5 10.5 3.2 3L15 6.5" {...stroke} /> },
  memorized_rejection: { tone: "bg-navy-soft text-navy", icon: <path d="M4 5h12v8H8l-4 3z" {...stroke} /> },
  generated_package: { tone: "bg-navy-soft text-navy", icon: <><circle cx="10" cy="10" r="6.5" {...stroke} /><path d="M10 7v3l2 1.5" {...stroke} /></> },
  executed_action: { tone: "bg-success-soft text-success", icon: <path d="M4 10h9M10 6l4 4-4 4" {...stroke} /> },
  agent_error: { tone: "bg-rejection-soft text-rejection", icon: <path d="M10 4v7M10 14.5v.5" {...stroke} /> },
  blocked_action: { tone: "bg-rejection-soft text-rejection", icon: <><circle cx="10" cy="10" r="6.5" {...stroke} /><path d="m5.5 14.5 9-9" {...stroke} /></> },
  insufficient_evidence: { tone: "bg-amber-soft text-amber-ink", icon: <path d="M10 4v7M10 14.5v.5" {...stroke} /> },
  decider_unavailable: { tone: "bg-amber-soft text-amber-ink", icon: <path d="M10 4v7M10 14.5v.5" {...stroke} /> },
  advanced_clock: { tone: "bg-line-soft text-ink-2", icon: <><circle cx="10" cy="10" r="6.5" {...stroke} /><path d="M10 6.5V10l2.5 1.5" {...stroke} /></> },
};
const BASE_STYLE = { tone: "bg-line-soft text-ink-2", icon: <circle cx="10" cy="10" r="2.5" {...stroke} /> };

function summary(data: Record<string, unknown>): string {
  if ("to" in data) return `${original(String(data.since))} → ${original(String(data.to))}${data.actor ? ` por ${original(String(data.actor))}` : ""}`;
  if ("decision" in data) {
    const reason = data.reason ? `: «${data.reason}»` : "";
    return `${original(String(data.decision))} ${data.action_id ? original(String(data.action_id)) : ""} (${data.user})${reason}`;
  }
  if ("simulated_date" in data) return `datos al ${data.simulated_date}`;
  return Object.entries(data)
    .filter(([, v]) => v !== null && v !== undefined && typeof v !== "object")
    .map(([k, v]) => `${legible(k)}: ${typeof v === "string" ? originalValue(v) : v}`)
    .join(" · ");
}

const eventName = (type: string) => EVENT_TYPE[type] ?? legible(type).charAt(0).toUpperCase() + legible(type).slice(1);

export default async function LogPage({ searchParams }: PageProps<"/bitacora">) {
  const { type } = await searchParams;
  const { integrates, events } = await api<Log>("/event_log");
  const counts = new Map<string, number>();
  events.forEach((e) => counts.set(e.type, (counts.get(e.type) ?? 0) + 1));
  const filter = typeof type === "string" && counts.has(type) ? type : null;
  const recent = [...events].reverse().filter((e) => !filter || e.type === filter);
  const chip = (active: boolean) =>
    `inline-flex min-h-9 items-center gap-1.5 rounded-doc border px-3 text-[14px] no-underline transition-colors duration-150 ease-[var(--ease-exit)] ${
      active ? "border-navy bg-navy text-paper" : "border-line bg-paper text-ink-2 hover:border-ink-3"}`;

  return (
    <main className="mx-auto max-w-[1080px] space-y-6 px-4 py-8 lg:px-8">
      <ControlHeader title="Bitácora" policies={["Auditoría encadenada"]}
        note="Todo lo que hicieron la detección automática, los agentes y las personas. Cada evento guarda la huella del anterior: cualquier cambio posterior rompe la cadena." />

      <p role="status" className={`flex items-center gap-2 rounded-doc border px-4 py-3 text-[15px] ${
        integrates ? "border-success/30 bg-success-soft text-success" : "border-rejection/40 bg-rejection-soft font-semibold text-rejection"}`}>
        <svg aria-hidden width="18" height="18" viewBox="0 0 20 20">
          {integrates ? <path d="m5 10.5 3.2 3L15 6.5" {...stroke} /> : <path d="m6 6 8 8M14 6l-8 8" {...stroke} />}
        </svg>
        {integrates ? `Cadena íntegra · ${count(events.length, "evento")}` : "La cadena de huellas no coincide: la bitácora fue alterada"}
      </p>

      {events.length > 0 && (
        <nav aria-label="Filtrar por tipo de evento" className="flex flex-wrap gap-2">
          <Link href="/bitacora" className={chip(!filter)} aria-current={!filter ? "page" : undefined}>Todos</Link>
          {[...counts].map(([t, n]) => (
            <Link key={t} href={`/bitacora?tipo=${encodeURIComponent(t)}`} className={chip(filter === t)} aria-current={filter === t ? "page" : undefined}>
              {eventName(t)} <span className="figure opacity-70">{n}</span>
            </Link>
          ))}
        </nav>
      )}

      {recent.length === 0 ? (
        <p className="rounded-doc border border-dashed border-line px-4 py-8 text-[16px] text-ink-2">
          Sin eventos todavía.
        </p>
      ) : (
        <ol className="relative space-y-3 before:absolute before:top-2 before:bottom-2 before:left-[19px] before:w-px before:bg-line">
          {recent.map((e) => {
            const style = STYLE[e.type] ?? BASE_STYLE;
            return (
              <li key={e.sequence} className="relative flex gap-4">
                <span aria-hidden className={`z-[1] grid size-10 shrink-0 place-items-center rounded-full ${style.tone}`}>
                  <svg width="18" height="18" viewBox="0 0 20 20">{style.icon}</svg>
                </span>
                <div className="min-w-0 flex-1 rounded-doc border border-line bg-paper px-4 py-3">
                  <p className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                    <span className="font-semibold text-ink">{eventName(e.type)}</span>
                    {e.alert_id && <Link href={`/bandeja/${e.alert_id}`} className="text-[14px] text-navy underline">{e.alert_id}</Link>}
                    <time dateTime={e.at} className="ml-auto text-[13px] text-ink-3">{dateTimeFormat(e.at)}</time>
                  </p>
                  {summary(e.data) && <p className="mt-1 text-[15px] [overflow-wrap:anywhere] text-ink-2">{summary(e.data)}</p>}
                  <p className="mt-1 text-[12px] text-ink-3" title={e.fingerprint}>N.º {e.sequence} · huella {e.fingerprint.slice(0, 10)}</p>
                </div>
              </li>
            );
          })}
        </ol>
      )}
    </main>
  );
}

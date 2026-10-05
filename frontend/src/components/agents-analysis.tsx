"use client";

import { useEffect, useState, useTransition } from "react";

import { analyze } from "@/app/actions";

type Step = { node: string; status: "start" | "end" | "error"; duration_ms?: number; detail?: string };

const STEP_NAME: Record<string, string> = {
  evidence: "Consultando la evidencia",
  analyst: "Analista: causa y hallazgos",
  verify_analysis: "Verificando las cifras del análisis",
  strategist: "Estratega: acción recomendada",
  verify_strategy: "Verificando las cifras de la propuesta",
  decider: "Decisor: revisión de la propuesta",
  package: "Armando el expediente",
  insufficient: "Evidencia insuficiente",
  execute: "Ejecutando en borrador",
};

function read(step: Step): string {
  if (step.status === "start") return "en curso";
  if (step.status === "error") return "error";
  return `${((step.duration_ms ?? 0) / 1000).toFixed(1).replace(".", ",")} s`;
}

/** Triggers the agents' analysis and shows each step as it happens. */
export function AgentsAnalysis({ alertId, status }: { alertId: string; status: string }) {
  const [steps, setSteps] = useState<Step[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();

  useEffect(() => {
    const source = new EventSource("/api/events");
    source.addEventListener("agent_step", (event) => {
      const data = JSON.parse((event as MessageEvent<string>).data) as Step & { alert_id: string };
      if (data.alert_id !== alertId) return;
      setSteps((previous) => {
        if (data.status === "start") return [...previous, data];
        const i = previous.findLastIndex((p) => p.node === data.node && p.status === "start");
        return i < 0 ? [...previous, data] : previous.map((p, j) => (j === i ? data : p));
      });
    });
    return () => source.close();
  }, [alertId]);

  const canAnalyze = status === "new" || status === "error";

  return (
    <section aria-labelledby="agentes-titulo" className="mt-8">
      <h2 id="agentes-titulo" className="text-[16px] font-semibold text-ink">
        Análisis de los agentes
      </h2>
      {canAnalyze && (
        <button
          type="button"
          disabled={pending}
          onClick={() =>
            start(async () => {
              setSteps([]);
              const result = await analyze(alertId);
              setError(result.ok ? null : result.message);
            })
          }
          className="mt-3 min-h-11 rounded-doc bg-navy px-6 text-[16px] font-semibold text-paper transition-transform duration-150 ease-[var(--ease-exit)] hover:bg-navy-2 active:scale-[0.98] disabled:opacity-60"
        >
          {pending ? "Iniciando…" : status === "error" ? "Reintentar el análisis" : "Analizar con agentes"}
        </button>
      )}
      {error && (
        <p role="alert" className="mt-3 text-[15px] text-rejection">
          {error}
        </p>
      )}
      {steps.length > 0 && (
        <ol aria-live="polite" className="mt-4 divide-y divide-line-soft border-y border-line-soft">
          {steps.map((step, i) => (
            <li key={i} className="flex items-baseline gap-4 py-2 text-[15px]">
              <span className="figure w-20 shrink-0 font-mono text-[13px] text-ink-3">{read(step)}</span>
              <span className={step.status === "error" ? "text-rejection" : "text-ink"}>
                {STEP_NAME[step.node] ?? step.node}
                {step.detail && <span className="block text-[14px] text-ink-3">{step.detail}</span>}
              </span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

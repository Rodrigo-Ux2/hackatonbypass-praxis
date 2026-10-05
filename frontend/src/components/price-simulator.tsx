"use client";

import { useState, useTransition } from "react";

import { simulatePrice, type SimulationResult } from "@/app/actions";
import { Note } from "@/components/labels";

const weights = new Intl.NumberFormat("es-CO", { style: "currency", currency: "COP", maximumFractionDigits: 0 });
const number = new Intl.NumberFormat("es-CO", { maximumFractionDigits: 1 });
const field = "mt-1 block w-36 rounded-doc border border-line bg-paper px-3 py-2 text-ink";
const LEVEL: Record<string, string> = { high: "Alta", medium: "Media", low: "Baja" };

/** Pricing simulator (CatBoost + reference elasticity) at the cutoff date. It does not publish prices. */
export function PriceSimulator({ cutoffDate, initialSku = "", initialCost }: {
  cutoffDate: string; initialSku?: string; initialCost?: number;
}) {
  const [sku, setSku] = useState(initialSku);
  const [cost, setCost] = useState(initialCost ? String(initialCost) : "");
  const [increase, setIncrease] = useState("30");
  const [elasticity, setElasticity] = useState("2");
  const [response, setResponse] = useState<SimulationResult | null>(null);
  const [pending, start] = useTransition();
  const r = response?.ok ? response.result : null;

  return (
    <section id="simulator" aria-labelledby="titulo-simulador" className="rounded-doc border border-line bg-paper p-5">
      <h2 id="titulo-simulador" className="flex items-center gap-2 font-display text-[20px] font-semibold">Evaluar un precio ante un nuevo costo
        <Note align="left" text="Usa el modelo de demanda entrenado hasta el corte y descarta precios bajo el margen mínimo. Sobre el precio más alto observado, la caída de demanda depende de la elasticidad de referencia, que es un supuesto. No cambia ningún precio." /></h2>
      <form className="mt-4 flex flex-wrap items-end gap-4" onSubmit={(e) => {
        e.preventDefault();
        start(async () => setResponse(await simulatePrice({
          sku: sku.trim().toUpperCase(), new_cost: Number(cost), cutoff_date: cutoffDate, horizon_days: 28,
          max_increase_pct: Number(increase), points_grid: 31, reference_elasticity: Number(elasticity),
        })));
      }}>
        <fieldset disabled={pending} className="contents">
          <label className="text-sm font-semibold">SKU
            <input required className={field} value={sku} onChange={(e) => setSku(e.target.value)} placeholder="P0001" />
          </label>
          <label className="text-sm font-semibold">Nuevo costo (COP)
            <input required className={field} type="number" min={1} step="any" value={cost} onChange={(e) => setCost(e.target.value)} />
          </label>
          <label className="text-sm font-semibold">Aumento máximo %
            <input required className={field} type="number" min={0} max={100} step="any" value={increase} onChange={(e) => setIncrease(e.target.value)} />
          </label>
          <label className="text-sm font-semibold">Elasticidad de referencia
            <input required className={field} type="number" min={0} max={6} step="0.1" value={elasticity} onChange={(e) => setElasticity(e.target.value)} />
          </label>
          <button className="min-h-11 rounded-doc bg-navy px-5 py-2 font-semibold text-paper hover:bg-navy-2 disabled:opacity-60" type="submit">
            {pending ? "Evaluando…" : "Evaluar"}
          </button>
        </fieldset>
      </form>
      {response && !response.ok && <p role="alert" className="mt-4 border border-rejection bg-paper p-4 text-rejection">{response.message}</p>}
      {r && (
        <div className="mt-5 border border-line bg-paper p-5" aria-live="polite">
          <p className="text-sm text-ink-2">{r.sku} · corte {r.cutoff_date} · modelo {r.model_id}</p>
          <p className={`mt-1 text-2xl font-semibold ${r.status === "VIABLE" ? "text-ink" : "text-rejection"}`}>{r.status}</p>
          <p className="mt-1 max-w-3xl text-ink-2">{r.reason}</p>
          <dl className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {([
              ["Precio actual", weights.format(r.current_price)],
              [r.status === "VIABLE" ? "Precio recomendado" : "Mejor precio evaluado",
                r.recommended_price ?? r.evaluated_best_price ? weights.format((r.recommended_price ?? r.evaluated_best_price)!) : "—"],
              ["Menor precio viable", r.viable_min_price ? `${weights.format(r.viable_min_price)} (+${number.format(r.min_increase_viable_pct ?? 0)}%)` : "—"],
              ["Precio mínimo por margen", weights.format(r.margin_min_price)],
              ["Margen actual → con nuevo costo", `${number.format(r.current_margin_pct)}% → ${number.format(r.margin_with_new_cost_pct)}% (mínimo ${number.format(r.min_margin_pct)}%)`],
              ["Demanda actual → estimada", `${number.format(r.current_demand)} → ${r.estimated_demand == null ? "—" : number.format(r.estimated_demand)} unidades`],
              ["Ganancia actual → estimada", `${weights.format(r.current_gain)} → ${r.estimated_gain == null ? "—" : weights.format(r.estimated_gain)}`],
              ["Confianza", `${LEVEL[r.confidence.level] ?? r.confidence.level} (${number.format(r.confidence.indicator)})`],
            ] as const).map(([title, value]) => (
              <div key={title}>
                <dt className="text-sm text-ink-2">{title}</dt>
                <dd className="figure mt-1 font-semibold">{value}</dd>
              </div>
            ))}
          </dl>
          {[...r.confidence.reasons, ...r.warnings].length > 0 && (
            <ul className="mt-4 list-disc space-y-1 pl-5 text-sm text-ink-2">
              {[...r.confidence.reasons, ...r.warnings].map((t) => <li key={t}>{t}</li>)}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}

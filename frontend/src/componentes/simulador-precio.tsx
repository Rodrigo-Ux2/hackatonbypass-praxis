"use client";

import { useState, useTransition } from "react";

import { simularPrecio, type ResultadoSimulacion } from "@/app/acciones";

const pesos = new Intl.NumberFormat("es-CO", { style: "currency", currency: "COP", maximumFractionDigits: 0 });
const numero = new Intl.NumberFormat("es-CO", { maximumFractionDigits: 1 });
const campo = "mt-1 block w-36 rounded-doc border border-linea bg-papel px-3 py-2 text-tinta";
const NIVEL: Record<string, string> = { alta: "Alta", media: "Media", baja: "Baja" };

/** Simulador de pricing existente (CatBoost + elasticidad de referencia) al corte del reloj. No publica precios. */
export function SimuladorPrecio({ fechaCorte, skuInicial = "", costoInicial }: {
  fechaCorte: string; skuInicial?: string; costoInicial?: number;
}) {
  const [sku, setSku] = useState(skuInicial);
  const [costo, setCosto] = useState(costoInicial ? String(costoInicial) : "");
  const [aumento, setAumento] = useState("30");
  const [elasticidad, setElasticidad] = useState("2");
  const [respuesta, setRespuesta] = useState<ResultadoSimulacion | null>(null);
  const [pendiente, iniciar] = useTransition();
  const r = respuesta?.ok ? respuesta.resultado : null;

  return (
    <section id="simulador" aria-labelledby="titulo-simulador" className="mt-10 border-t border-linea pt-6">
      <h2 id="titulo-simulador" className="font-display text-[20px] font-semibold">Simular un precio ante un nuevo costo</h2>
      <p className="mt-2 max-w-3xl text-sm text-tinta-2">
        Usa el modelo de demanda entrenado hasta el corte y descarta precios bajo el margen mínimo de la línea. Por encima
        del precio más alto observado, la caída de demanda depende sobre todo de la elasticidad de referencia, que es un
        supuesto. El resultado no cambia ningún precio.
      </p>
      <form className="mt-4 flex flex-wrap items-end gap-4" onSubmit={(e) => {
        e.preventDefault();
        iniciar(async () => setRespuesta(await simularPrecio({
          sku: sku.trim().toUpperCase(), nuevo_costo: Number(costo), fecha_corte: fechaCorte, horizonte_dias: 28,
          aumento_max_pct: Number(aumento), puntos_grid: 31, elasticidad_referencia: Number(elasticidad),
        })));
      }}>
        <fieldset disabled={pendiente} className="contents">
          <label className="text-sm font-semibold">SKU
            <input required className={campo} value={sku} onChange={(e) => setSku(e.target.value)} placeholder="P0001" />
          </label>
          <label className="text-sm font-semibold">Nuevo costo (COP)
            <input required className={campo} type="number" min={1} step="any" value={costo} onChange={(e) => setCosto(e.target.value)} />
          </label>
          <label className="text-sm font-semibold">Aumento máximo %
            <input required className={campo} type="number" min={0} max={100} step="any" value={aumento} onChange={(e) => setAumento(e.target.value)} />
          </label>
          <label className="text-sm font-semibold">Elasticidad de referencia
            <input required className={campo} type="number" min={0} max={6} step="0.1" value={elasticidad} onChange={(e) => setElasticidad(e.target.value)} />
          </label>
          <button className="min-h-11 rounded-doc bg-marino px-5 py-2 font-semibold text-papel hover:bg-marino-2 disabled:opacity-60" type="submit">
            {pendiente ? "Simulando…" : "Simular"}
          </button>
        </fieldset>
      </form>
      {respuesta && !respuesta.ok && <p role="alert" className="mt-4 border border-rechazo bg-papel p-4 text-rechazo">{respuesta.mensaje}</p>}
      {r && (
        <div className="mt-5 border border-linea bg-papel p-5" aria-live="polite">
          <p className="text-sm text-tinta-2">{r.sku} · corte {r.fecha_corte} · modelo {r.modelo_id}</p>
          <p className={`mt-1 text-2xl font-semibold ${r.estado === "VIABLE" ? "text-tinta" : "text-rechazo"}`}>{r.estado}</p>
          <p className="mt-1 max-w-3xl text-tinta-2">{r.motivo}</p>
          <dl className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {([
              ["Precio actual", pesos.format(r.precio_actual)],
              [r.estado === "VIABLE" ? "Precio recomendado" : "Mejor precio evaluado",
                r.precio_recomendado ?? r.precio_mejor_evaluado ? pesos.format((r.precio_recomendado ?? r.precio_mejor_evaluado)!) : "—"],
              ["Menor precio viable", r.precio_minimo_viable ? `${pesos.format(r.precio_minimo_viable)} (+${numero.format(r.aumento_minimo_viable_pct ?? 0)}%)` : "—"],
              ["Precio mínimo por margen", pesos.format(r.precio_minimo_margen)],
              ["Margen actual → con nuevo costo", `${numero.format(r.margen_actual_pct)}% → ${numero.format(r.margen_con_nuevo_costo_pct)}% (mínimo ${numero.format(r.margen_minimo_pct)}%)`],
              ["Demanda actual → estimada", `${numero.format(r.demanda_actual)} → ${r.demanda_estimada == null ? "—" : numero.format(r.demanda_estimada)} unidades`],
              ["Ganancia actual → estimada", `${pesos.format(r.ganancia_actual)} → ${r.ganancia_estimada == null ? "—" : pesos.format(r.ganancia_estimada)}`],
              ["Confianza", `${NIVEL[r.confianza.nivel] ?? r.confianza.nivel} (${numero.format(r.confianza.indicador)})`],
            ] as const).map(([titulo, valor]) => (
              <div key={titulo}>
                <dt className="text-sm text-tinta-2">{titulo}</dt>
                <dd className="cifra mt-1 font-semibold">{valor}</dd>
              </div>
            ))}
          </dl>
          {[...r.confianza.motivos, ...r.advertencias].length > 0 && (
            <ul className="mt-4 list-disc space-y-1 pl-5 text-sm text-tinta-2">
              {[...r.confianza.motivos, ...r.advertencias].map((t) => <li key={t}>{t}</li>)}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}

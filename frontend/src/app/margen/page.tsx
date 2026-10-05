import Link from "next/link";

import { ErrorNotice, TABLE_HEADER, ControlHeader, Figure, Data, Indicators, Read, TABLE_FRAME } from "@/components/control";
import { Note } from "@/components/labels";
import { MarginChart } from "@/components/margin-chart";
import { PriceSimulator } from "@/components/price-simulator";
import { api, ApiFailure, type MarginControl, type SimulationStatus } from "@/lib/api";
import { shortDateFormat, numberFormat, currencyFormat } from "@/lib/format";

type Line = MarginControl["lines"][number];

const LINE_STATUS: Record<Line["status"], string> = {
  normal: "Normal", drop: "Caída sobre el umbral", below_min: "Bajo el mínimo", without_data: "Sin historia suficiente",
};
const REVIEW_STATUS: Record<string, string> = { on_time: "En plazo", overdue: "Plazo vencido", reviewed: "Lista revisada" };
const pct = (v: number | null | undefined, decimals = 1) =>
  v == null ? "—" : `${v.toLocaleString("es-CO", { maximumFractionDigits: decimals })}%`;

function Dossier({ id, pending = "Pendiente de barrido" }: { id: string | null | undefined; pending?: string }) {
  return id ? <Link className="text-navy underline" href={`/bandeja/${id}`}>{id}</Link> : <span className="text-ink-3">{pending}</span>;
}

function Explanation({ line }: { line: Line }) {
  if (line.status === "drop" && line.explained_by !== null) {
    const main = line.explanation_causes[0];
    return <p className="mt-2 text-sm text-ink-2">
      Explica {pct((line.explained_part ?? 0)*100, 0)}:{" "}
      {main?.alert_id ? <Dossier id={main.alert_id} /> : main?.episode === "descuentos:fuera_politica"
        ? "descuentos sobre el tope" : main?.episode}
      <Note text="La caída ya la explica una causa detectada; no se abre otro expediente." />
    </p>;
  }
  if (line.status === "drop") {
    return <p className="mt-2 text-sm text-rejection">Sin causa única: <Dossier id={line.alert_id} /></p>;
  }
  if (line.status === "below_min") {
    return <p className="mt-2 text-sm text-ink-2">Revisión mensual en el Digest
      <Note text="Margen de 28 días bajo el mínimo sin una caída reciente." /></p>;
  }
  return null;
}

export default async function Margin({ searchParams }: PageProps<"/margen">) {
  const parameters = await searchParams;
  const initialSku = typeof parameters.sku === "string" ? parameters.sku : "";
  const initialCost = typeof parameters.cost === "string" ? Number(parameters.cost) || undefined : undefined;
  let control: MarginControl | null = null;
  let simulation: SimulationStatus | null = null;
  let error = "";
  try {
    [control, simulation] = await Promise.all([api<MarginControl>("/margin/control"), api<SimulationStatus>("/simulation")]);
  } catch (failure) {
    error = failure instanceof ApiFailure ? failure.message : "No se pudo conectar con el control de margen.";
  }
  const pending_items = control?.reviews.filter((r) => r.status !== "reviewed") ?? [];
  const atRisk = pending_items.reduce((s, r) => s + r.month_lost_margin_cop, 0);
  const lines = [...(control?.lines ?? [])].sort((a, b) =>
    Number(a.status === "normal") - Number(b.status === "normal") || a.line.localeCompare(b.line));

  const overdue = pending_items.filter((r) => r.status === "overdue");
  const leak = control?.prices_outside_list.reduce((s, p) => s + p.monthly_leak_cop, 0) ?? 0;
  const declining = lines.filter((l) => l.status === "drop" || l.status === "below_min");
  const nextTerm = pending_items.filter((r) => r.status === "on_time").sort((a, b) => a.deadline.localeCompare(b.deadline))[0];
  const pendingSkus = pending_items.reduce((s, r) => s + r.skus.length, 0);

  return (
    <main className="mx-auto max-w-[1440px] space-y-8 px-4 py-8 lg:px-8">
      <ControlHeader area="/margen" title="Erosión del margen" policies={["OPE-POL-007", "COM-POL-002"]}
        note={`Un alza de costo de más de ${control ? pct(control.rise_threshold_pct, 0) : "5%"} exige revisar el precio en ${control?.business_days_term ?? 10} días hábiles; ninguna línea debe quedar bajo su margen mínimo y no se vende bajo costo sin aprobación escrita. Si una causa ya detectada explica la caída, no se abre otro expediente.`} />

      {error && <ErrorNotice>{error}</ErrorNotice>}
      {control && <>
        <Indicators items={[
          { name: "Margen en riesgo al mes", value: currencyFormat(atRisk), highlighted: atRisk > 0, detail: `al ${shortDateFormat(control.cutoff_date)}` },
          { name: "Revisiones pendientes", value: numberFormat(pending_items.length),
            detail: overdue.length > 0 ? `${numberFormat(overdue.length)} con plazo vencido` : "todas en plazo" },
          { name: "Líneas en caída", value: numberFormat(declining.length), detail: `de ${numberFormat(lines.length)} líneas` },
          { name: "Precios bajo lista", value: numberFormat(control.prices_outside_list.length), detail: "últimos 7 días" },
        ]} />

        <Read
          situation={<>
            {declining.length === 0 && <p>Todas las líneas en rango.</p>}
            {declining.map((l) => (
              <Data key={l.line} tone="rejection" value={l.drop_pp != null && l.drop_pp > 0 ? `▼ ${numberFormat(l.drop_pp)} pts` : pct(l.margin_7d_pct, 2)}>{l.line}</Data>
            ))}
            <Data value={numberFormat(control.reviews.length)}>Proveedores con alza</Data>
          </>}
          unactioned={<>
            {atRisk + leak === 0
              ? <p>Nada en riesgo hoy.</p>
              : <>
                <Figure tone="rejection">{currencyFormat(atRisk + leak)}</Figure>
                <p className="text-[14px]">al mes</p>
                <Data value={currencyFormat(atRisk)}>Alzas sin ajustar</Data>
                <Data value={currencyFormat(leak)}>Precios bajo lista</Data>
              </>}
            {overdue.length > 0 && <Data value={numberFormat(overdue.length)} tone="rejection">Plazos vencidos</Data>}
          </>}
          action={<>
            {pendingSkus === 0 && control.prices_outside_list.length === 0 && <p>Nada que corregir.</p>}
            {pendingSkus > 0 && <Data tone="success" value={`${numberFormat(pendingSkus)} SKU`}>
              Revisar precio{nextTerm && ` antes del ${shortDateFormat(nextTerm.deadline)}`}</Data>}
            {control.prices_outside_list.length > 0 && <Data tone="success" value={numberFormat(control.prices_outside_list.length)}>Corregir precios bajo lista</Data>}
            <p className="pt-1"><Link href="#simulador" className="font-semibold text-navy underline">Evaluar un precio</Link></p>
          </>}
        />

        <section aria-labelledby="titulo-lineas">
          <h2 id="titulo-lineas" className="flex items-center gap-2 font-display text-[22px] font-semibold">
            Margen por línea
            <Note align="left" text={`Ventanas de 7 días. Caída: más de ${numberFormat(control.drop_threshold_pp)} puntos frente al promedio de las 8 ventanas previas. La línea discontinua es el mínimo de OPE-POL-007.`} />
          </h2>
          <div className="mt-4 grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {lines.map((l) => (
              <article key={l.line} className={`rounded-doc border bg-paper p-4 ${l.status === "drop" ? "border-rejection/40" : "border-line"}`}>
                <header className="flex flex-wrap items-baseline justify-between gap-2">
                  <h3 className="font-semibold">{l.line}</h3>
                  <span className={`text-sm font-semibold ${l.status === "drop" ? "text-rejection" : l.status === "below_min" ? "text-amber-ink" : "text-ink-2"}`}>
                    {LINE_STATUS[l.status]}
                  </span>
                </header>
                <p className="figure mt-1 text-sm text-ink-2">
                  7 días {pct(l.margin_7d_pct, 2)} · base {pct(l.base_8_windows_pct, 2)}
                  {l.drop_pp != null && l.drop_pp > 0 && <> · caída {numberFormat(l.drop_pp)} pts</>}
                  {" "}· proyectado {pct(l.projected_margin_pct, 2)}
                </p>
                <MarginChart line={l.line} series={l.series} min_value={l.min_margin_pct} />
                <Explanation line={l} />
                <details className="mt-2 text-sm">
                  <summary className="cursor-pointer text-ink-2">Ver valores</summary>
                  <table className="mt-2 w-full">
                    <caption className="sr-only">Margen de {l.line} por ventana de 7 días.</caption>
                    <thead><tr className="text-left text-ink-3"><th scope="col">Hasta</th><th scope="col">Margen</th><th scope="col">Ventas</th></tr></thead>
                    <tbody>{l.series.map((p) => <tr key={p.date}>
                      <td>{shortDateFormat(p.date)}</td><td className="figure">{pct(p.margin_pct, 2)}</td><td className="figure">{currencyFormat(p.sales_cop)}</td>
                    </tr>)}</tbody>
                  </table>
                </details>
              </article>
            ))}
          </div>
        </section>

        <section aria-labelledby="titulo-revisiones">
          <h2 id="titulo-revisiones" className="font-display text-[22px] font-semibold">Revisiones de precio por alza de costo</h2>
          {control.reviews.length === 0
            ? <p className="mt-2 text-ink-2">No hay alzas de costo sobre el umbral de la política al corte.</p>
            : <div className={`mt-3 ${TABLE_FRAME}`}>
              <table className="w-full text-sm">
                <caption className="sr-only">Alzas de costo sobre el umbral de OPE-POL-007 y el estado de su revisión de precio.</caption>
                <thead><tr className={TABLE_HEADER}>
                  {["Proveedor", "Alza", "SKU", "Plazo", "Estado", "Margen en riesgo al mes", "Ventas bajo costo", "Expediente"].map((c) =>
                    <th scope="col" key={c} className="px-3 py-2 font-semibold">{c}</th>)}
                </tr></thead>
                <tbody>{control.reviews.map((r) => (
                  <tr key={`${r.supplier_id}-${r.rise_date}`} className="border-b border-line-soft align-top">
                    <th scope="row" className="px-3 py-3 text-left font-semibold">{r.supplier_id}</th>
                    <td className="figure px-3 py-3">{pct(r.max_rise_pct)} el {shortDateFormat(r.rise_date)}</td>
                    <td className="px-3 py-3">
                      <ul className="space-y-1">{r.skus.map((s) => <li key={s.sku}>
                        <span className="font-mono">{s.sku}</span> · margen {pct(s.net_margin_before_pct)} → {pct(s.now_net_margin_pct)}
                        {" "}(mín. {pct(s.min_margin_pct, 0)}){" "}
                        <Link className="underline" href={`/margen?sku=${s.sku}&costo=${s.new_cost_cop}#simulador`}>evaluar precio</Link>
                      </li>)}</ul>
                    </td>
                    <td className="figure px-3 py-3">{shortDateFormat(r.deadline)}
                      {r.status === "on_time" && <span className="block text-ink-3">{r.remaining_business_days} días hábiles</span>}</td>
                    <td className={`px-3 py-3 font-semibold ${r.status === "overdue" ? "text-rejection" : "text-ink-2"}`}>{REVIEW_STATUS[r.status]}</td>
                    <td className="figure px-3 py-3">{currencyFormat(r.month_lost_margin_cop)}</td>
                    <td className="figure px-3 py-3">{numberFormat(r.sales_below_cost)}</td>
                    <td className="px-3 py-3"><Dossier id={r.alert_id} pending={r.status === "reviewed" ? "—" : "Pendiente de barrido"} /></td>
                  </tr>))}</tbody>
              </table>
            </div>}
        </section>

        <section aria-labelledby="titulo-precios">
          <h2 id="titulo-precios" className="font-display text-[22px] font-semibold">Ventas bajo la lista sin descuento registrado</h2>
          {control.prices_outside_list.length === 0
            ? <p className="mt-2 text-ink-2">En los últimos 7 días no hubo ventas a un precio menor que la lista vigente.</p>
            : <div className={`mt-3 ${TABLE_FRAME}`}>
              <table className="w-full text-sm">
                <caption className="sr-only">Precios facturados por debajo de la lista vigente en los últimos 7 días.</caption>
                <thead><tr className={TABLE_HEADER}>
                  {["SKU", "Precio facturado", "Lista vigente", "Costo", "Líneas", "Vendedores", "Bajo costo", "Fuga al mes", "Expediente"].map((c) =>
                    <th scope="col" key={c} className="px-3 py-2 font-semibold">{c}</th>)}
                </tr></thead>
                <tbody>{control.prices_outside_list.map((p) => (
                  <tr key={`${p.sku}-${p.unit_price_cop}`} className="border-b border-line-soft">
                    <th scope="row" className="px-3 py-3 text-left font-semibold">{p.sku}</th>
                    {[p.unit_price_cop, p.current_list_cop, p.unit_cost_cop].map((v, i) =>
                      <td key={i} className="figure px-3 py-3">{currencyFormat(v)}</td>)}
                    <td className="figure px-3 py-3">{numberFormat(p.lines)}</td>
                    <td className="px-3 py-3">{p.salespeople}{p.num_salespeople >= 2 && <span className="block text-[12px] text-ink-3">posible precio mal cargado</span>}</td>
                    <td className="figure px-3 py-3">{numberFormat(p.lines_below_cost)}</td>
                    <td className="figure px-3 py-3">{currencyFormat(p.monthly_leak_cop)}</td>
                    <td className="px-3 py-3"><Dossier id={p.alert_id} /></td>
                  </tr>))}</tbody>
              </table>
            </div>}
        </section>

        <details className="rounded-doc border border-line bg-paper p-5">
          <summary className="cursor-pointer font-display text-[20px] font-semibold">
            Costos con alza acumulada desde la última lista ({numberFormat(control.drift.length)} SKU)
          </summary>
          <p className="mt-2 max-w-3xl text-sm text-ink-2">
            Lectura acumulada de la misma regla: costo vigente frente al costo del día de la última lista. Va al Digest como
            revisión mensual por línea; las alzas puntuales ya están arriba.
          </p>
          {control.drift.length > 0 && <div className={`mt-3 ${TABLE_FRAME}`}>
            <table className="w-full text-sm">
              <caption className="sr-only">SKU cuyo costo acumula más del umbral desde la última lista.</caption>
              <thead><tr className={TABLE_HEADER}>
                {["SKU", "Línea", "Proveedor", "Última lista", "Costo de referencia → vigente", "Alza acumulada", "Margen de lista", "Margen en riesgo al mes"].map((c) =>
                  <th scope="col" key={c} className="px-3 py-2 font-semibold">{c}</th>)}
              </tr></thead>
              <tbody>{control.drift.map((d) => (
                <tr key={d.sku} className="border-b border-line-soft">
                  <th scope="row" className="px-3 py-2 text-left font-semibold">{d.sku}</th>
                  <td className="px-3 py-2">{d.line}</td>
                  <td className="px-3 py-2">{d.supplier_id ?? "—"}</td>
                  <td className="px-3 py-2">{shortDateFormat(d.list_date)}</td>
                  <td className="figure px-3 py-2">{currencyFormat(d.reference_cost_cop)} → {currencyFormat(d.current_cost_cop)}</td>
                  <td className="figure px-3 py-2">{pct(d.cumulative_rise_pct)}</td>
                  <td className={`figure px-3 py-2 ${d.list_margin_pct != null && d.list_margin_pct < d.min_margin_pct ? "font-semibold text-rejection" : ""}`}>
                    {pct(d.list_margin_pct)} (mín. {pct(d.min_margin_pct, 0)})</td>
                  <td className="figure px-3 py-2">{currencyFormat(d.month_lost_margin_cop)}</td>
                </tr>))}</tbody>
            </table>
          </div>}
        </details>
      </>}

      {simulation && <PriceSimulator key={`${initialSku}-${initialCost ?? ""}`} cutoffDate={simulation.simulated_date}
        initialSku={initialSku} initialCost={initialCost} />}
    </main>
  );
}

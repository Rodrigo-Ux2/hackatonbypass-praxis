import Link from "next/link";
import Form from "next/form";

import { ErrorNotice, PRIMARY_BUTTON, FIELD, ControlHeader, Figure, Data, Indicators, Read } from "@/components/control";
import { Note } from "@/components/labels";
import { StockoutRisk } from "@/components/stockout-risk";
import { api, ApiFailure, type ReplenishmentControl, type SimulationStatus, type InventoryPlan } from "@/lib/api";
import { shortDateFormat, numberFormat, currencyFormat } from "@/lib/format";


const labels = { keep: "Mantener", increase: "Aumentar", reduce: "Reducir", cancel: "Cancelar" };
const SIZE = 20;

export default async function Inventory({ searchParams }: PageProps<"/inventario">) {
  const parameters = await searchParams;
  const value = (key: string) => typeof parameters[key] === "string" ? parameters[key] as string : "";
  let error = "";
  let plan: InventoryPlan | null = null;
  const months = value("months") || "3";
  const sku = value("sku").trim();
  const warehouse = value("warehouse_id").trim();
  try {
    // The plan is always for the last day with data: the current model was trained up to that date.
    const cutoff = (await api<SimulationStatus>("/simulation")).simulated_date;
    const query = new URLSearchParams({ cutoff, months });
    if (sku) query.set("sku", sku);
    if (warehouse) query.set("warehouse_id", warehouse);
    plan = await api<InventoryPlan>(`/inventory/plan?${query}`);
  } catch (failure) {
    error = failure instanceof ApiFailure ? failure.message : "No se pudo conectar con el servicio de inventario.";
  }
  let risk: ReplenishmentControl | null = null;
  let riskError = "";
  try {
    risk = await api<ReplenishmentControl>("/inventory/risk");
  } catch (failure) {
    riskError = failure instanceof ApiFailure ? failure.message : "No se pudo consultar el riesgo de quiebre.";
  }
  const rows = risk?.rows ?? [];
  const severe = rows.filter((f) => f.status === "critical" || f.status === "in_danger");
  const salesInRisk = rows.reduce((s, f) => s + (f.sales_in_risk_cop ?? 0), 0);
  const firstStockout = rows.map((f) => f.estimated_stockout_date).filter((f): f is string => !!f).sort()[0];
  const overdueOrders = rows.filter((f) => f.overdue_po).length;
  const pagesTotal = Math.max(1, Math.ceil((plan?.results.length ?? 0) / SIZE));
  const page = Math.min(pagesTotal, Math.max(1, Number.parseInt(value("page"), 10) || 1));
  const visible = plan?.results.slice((page - 1) * SIZE, page * SIZE) ?? [];
  const pageLink = (p: number) => `/inventario?${new URLSearchParams({ months, sku, warehouse_id: warehouse, page: String(p) })}`;
  const first = plan?.results.flatMap((r) => r.months.slice(0, 1)) ?? [];
  const additionalPurchase = first.reduce((s, m) => s + m.recommended_quantity_to_buy, 0);
  const adjustments = first.reduce((s, m) => s + m.orders_readjustments.filter((a) => a.action !== "keep").length, 0);
  const metric = (name: string, group = "global") => {
    const metrics = plan?.model_validation[group] as Record<string, number | null> | undefined;
    const v = metrics?.[name];
    return typeof v === "number" ? numberFormat(v) : "—";
  };

  return (
    <main className="mx-auto max-w-[1440px] space-y-8 px-4 py-8 lg:px-8">
      <ControlHeader area="/inventario" title="Quiebre de stock" policies={["OPE-POL-007"]}
        note="Riesgo de quiebre al día y plan de compras por producto y bodega. Las recomendaciones quedan pendientes de revisión; las órdenes existentes conservan sus cantidades." />

      {risk && (
        <>
          <Indicators items={[
            { name: "Ventas en riesgo", value: currencyFormat(salesInRisk), highlighted: salesInRisk > 0 },
            { name: "Críticos", value: numberFormat(severe.length), detail: `${numberFormat(rows.length)} bajo mínimo` },
            { name: "Órdenes vencidas", value: numberFormat(overdueOrders), note: "Una orden vencida no cuenta como suministro." },
            { name: "Primer quiebre", value: firstStockout ? shortDateFormat(firstStockout) : "Ninguno" },
          ]} />
          <Read
            situation={rows.length === 0
              ? <p>Todo con cobertura.</p>
              : <>{(severe.length > 0 ? severe : rows).slice(0, 4).map((f) => (
                <Data key={`${f.sku}:${f.warehouse_id}`} tone={severe.length > 0 ? "rejection" : "ink"}
                  value={f.coverage_days == null ? "—" : `${numberFormat(f.coverage_days)} / ${f.min_coverage_days} días`}>{f.sku} · {f.warehouse_id}</Data>))}
              </>}
            unactioned={<>
              {salesInRisk > 0 ? <>
                <Figure tone="rejection">{currencyFormat(salesInRisk)}</Figure>
                <p className="text-[14px]">en ventas sin atender</p>
              </> : <p>Sin ventas en riesgo cuantificadas.</p>}
              {firstStockout && <Data value={shortDateFormat(firstStockout)} tone="rejection">Primer quiebre</Data>}
              {overdueOrders > 0 && <Data value={numberFormat(overdueOrders)}>Órdenes que no llegaron</Data>}
            </>}
            action={<>
              {plan && <>
                <Data tone="success" value={`${numberFormat(additionalPurchase)} u.`}>Comprar adicional</Data>
                <Data tone="success" value={numberFormat(adjustments)}>Órdenes a reajustar</Data>
              </>}
              {!plan && rows.length > 0 && <p>Adelantar entregas antes del quiebre.</p>}
              {rows.some((f) => f.alert_id) && <Data tone="success" value={numberFormat(rows.filter((f) => f.alert_id).length)}>Casos con opciones JEV</Data>}
            </>}
          />
        </>
      )}

      <StockoutRisk control={risk} error={riskError} />

      <Form action="/inventario" scroll={false} className="surface flex flex-wrap items-end gap-4 p-4">
        <label className="text-sm font-semibold">Meses
          <select className={FIELD} name="months" defaultValue={months}>
            {[1, 2, 3, 4, 5, 6].map((n) => <option key={n} value={n}>{n}</option>)}
          </select>
        </label>
        <label className="text-sm font-semibold">SKU
          <input className={`${FIELD} w-36`} name="sku" placeholder="Todos" defaultValue={sku} />
        </label>
        <label className="text-sm font-semibold">Bodega
          <input className={`${FIELD} w-40`} name="warehouse_id" placeholder="Todas" defaultValue={warehouse} />
        </label>
        <button className={PRIMARY_BUTTON} type="submit">Consultar plan</button>
      </Form>

      {error && <ErrorNotice>{error}</ErrorNotice>}
      {plan && <>
        <h2 className="font-display text-[22px] font-semibold">Plan de compras</h2>
        <Indicators items={[
          { name: "Productos / bodegas", value: numberFormat(plan.results.length) },
          { name: "Unidades adicionales", value: numberFormat(additionalPurchase), detail: "primer periodo" },
          { name: "Órdenes a reajustar", value: numberFormat(adjustments), detail: "primer periodo" },
        ]} />
        <p className="flex flex-wrap items-center gap-x-4 gap-y-1 rounded-doc bg-navy-soft px-4 py-3 text-sm">
          <span>Error del modelo <strong className="figure">{metric("mae")} u.</strong> · WAPE <strong className="figure">{metric("wape_pct")}%</strong></span>
          <span className="text-ink-2">referencia 30 días: {metric("mae", "baseline_30d")} u. · {metric("wape_pct", "baseline_30d")}%</span>
          <Note align="right" className="ml-auto" text={`Validación temporal. Modelo entrenado hasta ${shortDateFormat(plan.trained_model_until)}. Cobertura: A 10 días, B 7 y C 5. Demanda objetivo: ${plan.demand_target === "orders" ? "unidades solicitadas, incluidas cancelaciones sin fecha conocida" : "salidas de inventario atendidas"}. Las unidades adicionales aumentan una orden existente o crean una nueva; cada mes parte del plan del anterior.`} />
        </p>
        <div className="space-y-6">
          {visible.map((series) => (
            <article key={`${series.sku}:${series.warehouse_id}`} className="rounded-doc border border-line bg-paper p-4 sm:p-6">
              <h3 className="font-display text-[18px] font-semibold">{series.sku} <span className="text-ink-3">/</span> {series.warehouse_id}</h3>
              <p className="mt-1 text-sm text-ink-2">Clase {series.abc_class} · {series.abc_class_source === "current_catalog" ? "catálogo vigente" : "calculada al corte"}
                {" · "}Inventario actual: <strong>{numberFormat(series.current_inventory)}</strong>
                {" · "}Pendiente total: {numberFormat(series.total_pending_orders)}
                {" · "}Retrasado: {numberFormat(series.delayed_orders_units)}</p>
              <div className="mt-4 overflow-x-auto">
                <table className="w-full text-sm">
                  <caption className="sr-only">Plan mensual de {series.sku} en {series.warehouse_id}; cifras en unidades.</caption>
                  <thead><tr className="border-b border-line text-left text-ink-2">
                    {["Mes", "Demanda prevista", "Stock inicial", "OC del mes", "Seguridad", "Compra adicional", "Orden nueva", "Stock final"].map((c) =>
                      <th scope="col" key={c} className="px-3 py-2 font-semibold first:pl-0">{c}</th>)}
                  </tr></thead>
                  <tbody>{series.months.map((m) => <tr key={m.month} className="border-b border-line-soft">
                    <th scope="row" className="whitespace-nowrap py-3 pr-3 text-left font-medium">{m.month}{m.partial_period ? " (parcial)" : ""}</th>
                    {[m.forecast_demand, m.projected_initial_inventory, m.pending_orders, m.stock_security,
                      m.recommended_quantity_to_buy, m.new_order_quantity, m.projected_final_inventory].map((n, i) =>
                      <td key={i} className={`figure px-3 py-3 ${i === 4 ? "font-semibold text-navy" : ""}`}>{numberFormat(n)}</td>)}
                  </tr>)}</tbody>
                </table>
              </div>
              <details className="mt-4">
                <summary className="cursor-pointer font-semibold text-navy">Ver reajustes exactos y condiciones de entrega</summary>
                {series.months.map((m) => <div key={m.month} className="mt-4 border-t border-line-soft pt-3 text-sm">
                  <h3 className="font-semibold">{m.month} · {shortDateFormat(m.start)} — {shortDateFormat(m.end)}</h3>
                  {m.orders_readjustments.length > 0 && <ul className="mt-2 space-y-2">{m.orders_readjustments.map((a) => <li key={a.po_id}>
                    <strong>{labels[a.action]} {a.po_id}</strong> · {a.supplier_id} · llegada {shortDateFormat(a.expected_date)}:
                    {" "}{numberFormat(a.current_quantity)} → {numberFormat(a.recommended_quantity)} unidades
                    {" "}({a.difference_units > 0 ? "+" : ""}{numberFormat(a.difference_units)}).
                  </li>)}</ul>}
                  {m.new_order_quantity > 0 && <p className="mt-2">Crear una orden por <strong>{numberFormat(m.new_order_quantity)} unidades</strong>.</p>}
                  {m.orders_readjustments.length === 0 && m.new_order_quantity === 0 && <p className="mt-2">El stock proyectado cubre este periodo.</p>}
                  {m.method === "baseline_short_history" && <p className="mt-2">Historia corta: se utilizó el promedio observado.</p>}
                  {m.warnings.map((a) => <p key={a} className="mt-2 text-ink-2">{a}</p>)}
                </div>)}
                {series.orders_outside_plan.map((a) => <p key={a.po_id} className="mt-3 text-sm">
                  <strong>Mantener {a.po_id}: {numberFormat(a.recommended_quantity)} unidades</strong> (diferencia: 0). {a.reason}
                </p>)}
              </details>
            </article>
          ))}
        </div>
        <nav aria-label="Páginas del plan" className="flex items-center justify-between text-sm">
          {page > 1 ? <Link href={pageLink(page - 1)}>← Anterior</Link> : <span />}
          <p>Página {page} de {pagesTotal} · {plan.results.length} combinaciones</p>
          {page < pagesTotal ? <Link href={pageLink(page + 1)}>Siguiente →</Link> : <span />}
        </nav>
        <details className="rounded-doc border border-line bg-paper p-4 text-sm text-ink-2">
          <summary className="cursor-pointer font-semibold">Supuestos y alcance del plan</summary>
          <ul className="mt-3 list-disc space-y-2 pl-5">{plan.warnings.map((a) => <li key={a}>{a}</li>)}</ul>
        </details>
      </>}
    </main>
  );
}

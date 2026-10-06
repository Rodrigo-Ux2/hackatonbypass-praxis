"use client";

import Form from "next/form";
import { useState, type ReactNode } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { FIELD, PRIMARY_BUTTON, TABLE_FRAME, TABLE_HEADER } from "@/components/control";
import { Icon } from "@/components/icon";
import { currencyFormat, numberFormat, shortDateFormat } from "@/lib/format";
import type { components } from "@/lib/api-types";

type Overview = components["schemas"]["DashboardOverview"];
type Point = components["schemas"]["DashboardPoint"];
type Granularity = "day" | "week" | "month" | "quarter";
type Metric = "active_customers" | "margin_pct" | "stock_products" | "inactive_products";
const GROUPS: Record<Granularity, string> = { day: "Diaria", week: "Semanal", month: "Mensual", quarter: "Trimestral" };
const valueLabel = (value: number | null | undefined, percentage = false) => value == null ? "Sin datos" : `${numberFormat(value)}${percentage ? " %" : ""}`;

function rangeStart(end: string, period: string, earliest: string) {
  const day = new Date(`${end}T00:00:00Z`);
  if (period === "30d") day.setUTCDate(day.getUTCDate() - 29);
  else {
    const originalDay = day.getUTCDate();
    day.setUTCDate(1);
    day.setUTCMonth(day.getUTCMonth() - Number.parseInt(period));
    const last = new Date(Date.UTC(day.getUTCFullYear(), day.getUTCMonth() + 1, 0)).getUTCDate();
    day.setUTCDate(Math.min(originalDay, last) + 1);
  }
  return [day.toISOString().slice(0, 10), earliest].sort()[1];
}

function DashboardFilters({ data, period: initialPeriod, group, onGroup }: {
  data: Overview; period: string; group: Granularity; onGroup: (value: Granularity) => void;
}) {
  const [period, setPeriod] = useState(initialPeriod);
  const [customStart, setCustomStart] = useState(data.start);
  const [customEnd, setCustomEnd] = useState(data.end);
  const custom = period === "custom";
  const selectedEnd = custom ? customEnd : data.cutoff_date;
  const selectedStart = custom ? customStart : rangeStart(data.cutoff_date, period, data.history_start);
  return <Form action="/dashboard" scroll={false} className="surface p-4 sm:p-5" aria-label="Filtros del dashboard">
    <div className="flex flex-wrap items-end gap-3">
      <label className="min-w-40 flex-1 text-[12px] font-semibold text-ink-2">Período
        <select name="period" value={period} onChange={(e) => setPeriod(e.target.value)} className={`${FIELD} w-full text-[14px]`}>
          <option value="30d">Últimos 30 días</option><option value="3m">Últimos 3 meses</option>
          <option value="6m">Últimos 6 meses</option><option value="12m">Últimos 12 meses</option><option value="custom">Personalizado</option>
        </select>
      </label>
      {custom ? <>
        <label className="min-w-36 flex-1 text-[12px] font-semibold text-ink-2">Desde
          <input name="start" type="date" required min={data.history_start} max={selectedEnd} value={customStart} onChange={(e) => setCustomStart(e.target.value)} className={`${FIELD} w-full text-[14px]`} />
        </label>
        <label className="min-w-36 flex-1 text-[12px] font-semibold text-ink-2">Hasta
          <input name="end" type="date" required min={customStart || data.history_start} max={data.cutoff_date} value={customEnd} onChange={(e) => setCustomEnd(e.target.value)} className={`${FIELD} w-full text-[14px]`} />
        </label>
      </> : <><input type="hidden" name="start" value={selectedStart} /><input type="hidden" name="end" value={selectedEnd} /></>}
      <label className="min-w-36 flex-1 text-[12px] font-semibold text-ink-2">Granularidad de los gráficos
        <select name="granularity" value={group} onChange={(e) => onGroup(e.target.value as Granularity)} className={`${FIELD} w-full text-[14px]`}>
          {Object.entries(GROUPS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
      </label>
      <label className="min-w-40 flex-1 text-[12px] font-semibold text-ink-2">Ventana sin ventas
        <select name="inactive_months" defaultValue={data.inactive_months} className={`${FIELD} w-full text-[14px]`}>
          {Array.from({ length: 12 }, (_, i) => i + 1).map((m) => <option key={m} value={m}>{m} {m === 1 ? "mes" : "meses"} sin vender</option>)}
        </select>
      </label>
      <button type="submit" className={`${PRIMARY_BUTTON} text-[13px]`}>Aplicar período</button>
    </div>
    <p className="mt-3 text-[12px] text-ink-3">El período controla la vista comercial. Cada gráfico permite cambiar su propia granularidad.</p>
  </Form>;
}

function Trend({ data, metric, title, subtitle, group, color }: {
  data: Overview; metric: Metric; title: string; subtitle: string; group: Granularity; color: string;
}) {
  const [override, setOverride] = useState<Granularity | "global">("global");
  const selected = override === "global" ? group : override;
  const points = data.series[selected] ?? [];
  const percentage = metric === "margin_pct";
  const available = points.some((p) => p[metric] != null);
  const label = (iso: string) => {
    const date = new Date(`${iso}T00:00:00Z`);
    if (selected === "quarter") return `T${Math.floor(date.getUTCMonth() / 3) + 1} ${date.getUTCFullYear()}`;
    return new Intl.DateTimeFormat("es-CO", { month: "short", ...(selected === "month" ? { year: "2-digit" } : { day: "numeric" }), timeZone: "UTC" }).format(date);
  };
  return <section className="surface min-w-0 p-5" aria-label={title}>
    <header className="flex flex-wrap items-start justify-between gap-3">
      <div className="min-w-0 flex-1 basis-48"><h3 className="font-display text-[17px] font-semibold tracking-tight">{title}</h3><p className="mt-1 text-[12px] text-ink-3">{subtitle}</p></div>
      <select aria-label={`Granularidad: ${title}`} value={override} onChange={(e) => setOverride(e.target.value as Granularity | "global")}
        className="min-h-10 max-w-full rounded-lg border border-line bg-paper px-2 text-[12px] text-ink-2">
        <option value="global">Global · {GROUPS[group]}</option>
        {Object.entries(GROUPS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </select>
    </header>
    <div className="mt-5 h-52 w-full min-w-0" role="img" aria-label={`${title}, agrupación ${GROUPS[selected].toLowerCase()}. Valores disponibles en Ver datos del gráfico.`}>
      {available ? <ResponsiveContainer width="100%" height="100%">
        <LineChart data={points} margin={{ top: 12, right: 14, bottom: 4, left: 0 }} accessibilityLayer>
          <CartesianGrid vertical={false} stroke="var(--line-soft)" />
          <XAxis dataKey="start" tickFormatter={label} tick={{ fill: "var(--ink-3)", fontSize: 11 }} tickLine={false} axisLine={false} minTickGap={36} />
          <YAxis width={50} tickFormatter={(v: number) => valueLabel(v, percentage)} allowDecimals={percentage} tick={{ fill: "var(--ink-3)", fontSize: 11 }} tickLine={false} axisLine={false} />
          <Tooltip isAnimationActive={false} content={({ active, payload }) => {
            const point = payload?.[0]?.payload as Point | undefined;
            if (!active || !point) return null;
            return <div className="rounded-xl border border-line bg-paper p-3 text-[12px] shadow-md">
              <p className="font-semibold">{valueLabel(point[metric], percentage)}{percentage ? " de margen" : metric === "active_customers" ? " clientes" : " productos"}</p>
              <p className="mt-1 text-ink-3">{shortDateFormat(point.start)} – {shortDateFormat(point.end)}</p>
              {percentage && <p className="mt-1 text-ink-2">Utilidad bruta {currencyFormat(point.gross_profit_cop)}<br />Ventas {currencyFormat(point.sales_cop)}</p>}
              {metric === "stock_products" && <p className="mt-1 text-ink-2">{valueLabel(point.stock_units)} unidades al cierre</p>}
            </div>;
          }} />
          <Line type="linear" dataKey={metric} stroke={color} strokeWidth={2.5} dot={points.length < 15 ? { r: 3, fill: color, strokeWidth: 0 } : false}
            activeDot={{ r: 5 }} connectNulls={false} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer> : <div className="flex h-full items-center justify-center rounded-xl bg-desk/60 p-5 text-center text-[13px] text-ink-3">{percentage ? "Sin ventas facturadas en este período." : "Sin historia suficiente para mostrar este gráfico."}</div>}
    </div>
    <details className="mt-3 border-t border-line-soft pt-3 text-[12px] text-ink-3">
      <summary className="cursor-pointer font-medium">Ver datos del gráfico · {GROUPS[selected]}</summary>
      <div className="mt-3 max-h-52 overflow-auto"><table className="w-full text-left"><caption className="sr-only">{title}</caption>
        <thead><tr><th className="p-2">Intervalo</th><th className="p-2 text-right">{percentage ? "Margen bruto" : metric === "active_customers" ? "Clientes únicos" : "Productos"}</th></tr></thead>
        <tbody>{points.map((p) => <tr key={p.start} className="border-t border-line-soft"><td className="p-2">{shortDateFormat(p.start)} – {shortDateFormat(p.end)}</td><td className="figure p-2 text-right">{valueLabel(p[metric], percentage)}</td></tr>)}</tbody>
      </table></div>
    </details>
  </section>;
}

function InactiveProducts({ data }: { data: Overview }) {
  const [query, setQuery] = useState("");
  const [stockOnly, setStockOnly] = useState(false);
  const [page, setPage] = useState(0);
  const normalize = (value: string) => value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  const products = data.inactive_products.filter((p) => (!stockOnly || (p.stock_units ?? 0) > 0) && normalize(`${p.sku} ${p.name} ${p.line}`).includes(normalize(query)));
  const pages = Math.max(1, Math.ceil(products.length / 8));
  const currentPage = Math.min(page, pages - 1);
  const available = data.summary.inactive_products != null;
  return <section className="surface overflow-hidden" aria-labelledby="inactive-products">
    <header className="flex flex-wrap items-center justify-between gap-4 p-5">
      <div><h2 id="inactive-products" className="font-display text-[19px] font-semibold tracking-tight">Productos sin una sola venta</h2>
        <p className="mt-1 text-[13px] text-ink-3">Sin unidades facturadas del {shortDateFormat(data.inactive_since)} al {shortDateFormat(data.end)}.</p></div>
      <div className="rounded-xl bg-amber-soft px-4 py-2"><p className="text-[11px] font-semibold text-amber-ink">Capital en stock sin ventas</p><p className="figure mt-0.5 text-[18px] font-semibold text-amber-ink">{data.summary.inactive_stock_value_cop == null ? "Sin datos" : currencyFormat(data.summary.inactive_stock_value_cop)}</p></div>
    </header>
    <div className="flex flex-wrap items-center gap-4 border-t border-line-soft px-5 py-3">
      <label className="min-w-0 flex-1 basis-56"><span className="sr-only">Buscar producto sin ventas</span><input type="search" placeholder="Buscar por producto, SKU o línea…" value={query} onChange={(e) => { setQuery(e.target.value); setPage(0); }} className={`${FIELD} mt-0 w-full text-[13px]`} /></label>
      <label className="flex items-center gap-2 text-[13px] text-ink-2"><input type="checkbox" checked={stockOnly} onChange={(e) => { setStockOnly(e.target.checked); setPage(0); }} className="size-4 accent-accent" />Solo con stock</label>
    </div>
    {!available ? <p className="px-5 pb-6 text-[13px] text-ink-3">No hay historia suficiente para evaluar {data.inactive_months} meses completos sin ventas.</p>
      : !products.length ? <p className="px-5 pb-6 text-[13px] text-ink-3">{query || stockOnly ? "Ningún producto coincide con estos filtros." : "Todos los productos registraron ventas durante esta ventana."}</p>
      : <><div className={`${TABLE_FRAME} rounded-none border-x-0`}><table className="w-full min-w-[680px] text-[13px]">
        <caption className="sr-only">Productos sin ventas, ordenados por valor del stock</caption>
        <thead className={TABLE_HEADER}><tr><th className="px-5 py-3 font-medium">Producto / SKU</th><th className="px-4 py-3 font-medium">Línea</th><th className="px-4 py-3 text-right font-medium">Unidades en stock</th><th className="px-4 py-3 text-right font-medium">Valor al costo</th><th className="px-5 py-3 font-medium">Última venta registrada</th></tr></thead>
        <tbody>{products.slice(currentPage * 8, currentPage * 8 + 8).map((p) => <tr key={p.sku} className="border-t border-line-soft">
          <td className="px-5 py-3"><p className="font-semibold text-ink">{p.name}</p><p className="mt-0.5 text-[11px] text-ink-3">{p.sku}</p></td><td className="px-4 py-3 text-ink-2">{p.line}</td>
          <td className="figure px-4 py-3 text-right">{valueLabel(p.stock_units)}</td><td className="figure px-4 py-3 text-right">{p.stock_value_cop == null ? "Sin datos" : currencyFormat(p.stock_value_cop)}</td>
          <td className="px-5 py-3 text-ink-2">{p.last_sale ? shortDateFormat(p.last_sale) : "Sin ventas en el historial"}</td>
        </tr>)}</tbody>
      </table></div><div className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 text-[12px] text-ink-3">
        <span>{numberFormat(products.length)} productos · página {currentPage + 1} de {pages}</span><div className="flex gap-2">
          <button className="min-h-10 rounded-lg border border-line px-3 disabled:opacity-40" disabled={currentPage === 0} onClick={() => setPage(currentPage - 1)}>Anterior</button>
          <button className="min-h-10 rounded-lg border border-line px-3 disabled:opacity-40" disabled={currentPage + 1 >= pages} onClick={() => setPage(currentPage + 1)}>Siguiente</button>
        </div></div></>}
  </section>;
}

export function DashboardMetrics({ data, granularity, period, modules }: { data: Overview; granularity: Granularity; period: string; modules: ReactNode }) {
  const [group, setGroup] = useState(granularity);
  const s = data.summary;
  const cards = [
    { title: "Clientes activos", value: valueLabel(s.active_customers), detail: `${numberFormat(s.total_customers)} clientes registrados · compradores únicos del período`, icon: "customers", color: "blue" },
    { title: "Margen de ganancia", value: valueLabel(s.margin_pct, true), detail: `${currencyFormat(s.gross_profit_cop)} de utilidad bruta · ventas ${currencyFormat(s.sales_cop)}`, icon: "margin", color: "green" },
    { title: "Productos en stock", value: valueLabel(s.stock_products), detail: `${valueLabel(s.stock_units)} unidades entre todas las bodegas · al cierre`, icon: "stock", color: "cyan" },
    { title: "Productos sin ventas", value: valueLabel(s.inactive_products), detail: `${data.inactive_months} meses sin vender · ${valueLabel(s.inactive_stock_products)} productos con stock`, icon: "clock", color: "pink" },
  ];
  return <div className="space-y-6">
    <DashboardFilters data={data} period={period} group={group} onGroup={setGroup} />
    <section aria-labelledby="business-metrics" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2"><h2 id="business-metrics" className="font-display text-[19px] font-semibold tracking-tight">La operación en cifras</h2><p className="text-[12px] text-ink-3">{shortDateFormat(data.start)} – {shortDateFormat(data.end)} · COP</p></div>
      <dl className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{cards.map((card) => <div key={card.title} className="surface min-w-0 p-5">
        <div className="flex items-center justify-between gap-2"><dt className="text-[13px] font-medium text-ink-2">{card.title}</dt><span className={`grid size-9 shrink-0 place-items-center rounded-xl color-${card.color}`}><Icon name={card.icon} size={18} /></span></div>
        <dd className="figure mt-3 font-display text-[34px] leading-none font-semibold tracking-[-0.04em]">{card.value}</dd><dd className="mt-3 text-[12px] leading-relaxed text-ink-3">{card.detail}</dd>
      </div>)}</dl>
    </section>
    {modules}
    <section aria-labelledby="business-trends" className="space-y-4">
      <h2 id="business-trends" className="font-display text-[19px] font-semibold tracking-tight">Evolución del negocio</h2>
      <div className="grid gap-4 xl:grid-cols-2">
        <Trend data={data} metric="active_customers" title="Actividad de clientes" subtitle="Clientes únicos con compras facturadas en cada intervalo." group={group} color="var(--primary)" />
        <Trend data={data} metric="margin_pct" title="Evolución del margen bruto" subtitle="Utilidad bruta sobre ventas netas de cada intervalo." group={group} color="var(--success)" />
        <Trend data={data} metric="stock_products" title="Disponibilidad de productos" subtitle="SKU con existencias al cierre de cada intervalo." group={group} color="var(--secondary-ink)" />
        <Trend data={data} metric="inactive_products" title="Productos sin movimiento comercial" subtitle={`Sin ventas en los ${data.inactive_months} meses anteriores a cada cierre.`} group={group} color="var(--rejection)" />
      </div>
    </section>
    <InactiveProducts data={data} />
    <details className="rounded-xl border border-line bg-paper px-5 py-3 text-[12px] text-ink-3"><summary className="cursor-pointer font-semibold text-ink-2">Cómo se calculan estas cifras</summary><ul className="mt-3 list-disc space-y-2 pl-4">{data.notes.map((note) => <li key={note}>{note}</li>)}</ul></details>
  </div>;
}

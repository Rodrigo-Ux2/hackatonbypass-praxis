"use client";

import { useRouter } from "next/navigation";
import { useId, useState, useTransition, type FormEvent, type ReactNode } from "react";
import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { FIELD, PRIMARY_BUTTON, TABLE_FRAME, TABLE_HEADER } from "@/components/control";
import { Icon } from "@/components/icon";
import { GRANULARITIES, comparisonLabel, intervalLabel, isPartial, type Granularity } from "@/lib/dashboard";
import { count, currencyFormat, numberFormat, shortCurrencyFormat, shortDateFormat } from "@/lib/format";
import type { components } from "@/lib/api-types";

type Overview = components["schemas"]["DashboardOverview"];
type Point = components["schemas"]["DashboardPoint"];
type Metric = "sales_cop" | "active_customers" | "margin_pct" | "stock_products" | "inactive_products";
const PERIODS = [["30d", "30 días"], ["3m", "3 meses"], ["6m", "6 meses"], ["12m", "12 meses"],
  ["custom", <><span className="sm:hidden">Rango</span><span className="hidden sm:inline">Personalizado</span></>]] as const;
const valueLabel = (value: number | null | undefined, percentage = false) => value == null ? "Sin datos" : `${numberFormat(value)}${percentage ? " %" : ""}`;
const percent = (value: number) => `${numberFormat(value)} %`;

/** Flow metrics add up inside each interval, so an interval cut by the range edges is not comparable with a full one. */
const METRICS: Record<Metric, { title: string; subtitle: string; column: string; flow: boolean; lowerIsBetter?: boolean;
  format: (value: number) => string; axis: (value: number) => string }> = {
  sales_cop: { title: "Ventas netas", subtitle: "Ventas facturadas en cada intervalo, sin cancelaciones ni pedidos pendientes.", column: "Ventas netas",
    flow: true, format: currencyFormat, axis: shortCurrencyFormat },
  active_customers: { title: "Actividad de clientes", subtitle: "Clientes únicos con compras facturadas en cada intervalo.", column: "Clientes únicos",
    flow: true, format: (v) => count(v, "cliente"), axis: numberFormat },
  margin_pct: { title: "Evolución del margen bruto", subtitle: "Utilidad bruta sobre ventas netas de cada intervalo.", column: "Margen bruto",
    flow: true, format: (v) => `${percent(v)} de margen`, axis: percent },
  stock_products: { title: "Disponibilidad de productos", subtitle: "SKU con existencias al cierre de cada intervalo.", column: "Productos",
    flow: false, format: (v) => count(v, "producto"), axis: numberFormat },
  inactive_products: { title: "Productos sin movimiento comercial", subtitle: "", column: "Productos", flow: false, lowerIsBetter: true,
    format: (v) => count(v, "producto"), axis: numberFormat },
};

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

function Segmented<T extends string>({ label, options, value, onChange }: {
  label: string; options: readonly (readonly [T, ReactNode])[]; value: T; onChange: (value: T) => void;
}) {
  const id = useId();
  return <div className="flex min-w-0 max-w-full flex-col gap-1 sm:flex-row sm:items-center sm:gap-2">
    <span id={id} className="text-[12px] font-semibold text-ink-2">{label}</span>
    <div role="group" aria-labelledby={id} className="flex max-w-full overflow-x-auto rounded-xl border border-line bg-desk p-0.5">
      {options.map(([option, text]) => <button key={option} type="button" aria-pressed={option === value} onClick={() => onChange(option)}
        className={`min-h-9 shrink-0 rounded-[10px] px-2.5 text-[13px] sm:px-3 whitespace-nowrap transition-colors ${option === value ? "bg-paper font-semibold text-ink shadow-sm ring-1 ring-line" : "font-medium text-ink-3 hover:text-ink"}`}>{text}</button>)}
    </div>
  </div>;
}

type Filters = { period: string; start: string; end: string; inactive: number };

/** One row above everything it scopes. Presets apply on click; only a custom range needs confirming. */
function Toolbar({ data, period, group, pending, onGroup, onApply }: {
  data: Overview; period: string; group: Granularity; pending: boolean; onGroup: (value: Granularity) => void; onApply: (filters: Filters) => void;
}) {
  const [selected, setSelected] = useState(period);
  const [customStart, setCustomStart] = useState(data.start);
  const [customEnd, setCustomEnd] = useState(data.end);
  const [inactive, setInactive] = useState(data.inactive_months);
  const choosePeriod = (value: string) => {
    setSelected(value);
    if (value !== "custom") onApply({ period: value, start: rangeStart(data.cutoff_date, value, data.history_start), end: data.cutoff_date, inactive });
  };
  const applyRange = (event: FormEvent) => {
    event.preventDefault();
    onApply({ period: "custom", start: customStart, end: customEnd, inactive });
  };
  // While sticky, a strip of the page background hides what scrolls by above the bar.
  return <div className="z-10 lg:sticky lg:top-0 lg:-mt-3 lg:bg-desk lg:pt-3"><section aria-label="Filtros del dashboard" className="surface p-3 sm:px-4 lg:shadow-[0_6px_20px_-12px_color-mix(in_srgb,var(--dark)_30%,transparent)]">
    <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
      <Segmented label="Período" options={PERIODS} value={selected} onChange={choosePeriod} />
      <Segmented label="Agrupar por" options={Object.entries(GRANULARITIES).map(([value, g]) => [value as Granularity, g.short] as const)} value={group} onChange={onGroup} />
      <label className="flex flex-col gap-1 text-[12px] font-semibold text-ink-2 sm:flex-row sm:items-center sm:gap-2">Ventana sin ventas
        <select value={inactive} onChange={(e) => { const months = Number(e.target.value); setInactive(months); onApply({ period, start: data.start, end: data.end, inactive: months }); }}
          className="min-h-10 rounded-xl border border-line bg-paper px-2 text-[13px] font-medium text-ink">
          {Array.from({ length: 12 }, (_, i) => i + 1).map((m) => <option key={m} value={m}>{m} {m === 1 ? "mes" : "meses"}</option>)}
        </select>
      </label>
      <p className="flex items-center gap-2 text-[12px] font-medium text-ink-2" aria-live="polite">
        {pending && <><span className="size-3 rounded-full border-2 border-line border-t-accent motion-safe:animate-spin" aria-hidden />Actualizando…</>}
      </p>
    </div>
    {selected === "custom" && <form onSubmit={applyRange} className="mt-3 flex flex-wrap items-end gap-3 border-t border-line-soft pt-3">
      <label className="min-w-36 text-[12px] font-semibold text-ink-2">Desde
        <input type="date" required min={data.history_start} max={customEnd} value={customStart} onChange={(e) => setCustomStart(e.target.value)} className={`${FIELD} w-full text-[14px]`} />
      </label>
      <label className="min-w-36 text-[12px] font-semibold text-ink-2">Hasta
        <input type="date" required min={customStart || data.history_start} max={data.cutoff_date} value={customEnd} onChange={(e) => setCustomEnd(e.target.value)} className={`${FIELD} w-full text-[14px]`} />
      </label>
      <button type="submit" className={`${PRIMARY_BUTTON} text-[13px]`}>Aplicar rango</button>
      {period !== "custom" && <button type="button" onClick={() => setSelected(period)} className="min-h-11 rounded-doc px-3 text-[13px] font-semibold text-ink-2 hover:bg-desk">Cancelar</button>}
    </form>}
  </section></div>;
}

/** Shape of the trend only: values live in the charts and their tables below. */
function Sparkline({ values }: { values: (number | null)[] }) {
  const known = values.filter((v): v is number => v != null);
  if (known.length < 2) return <div className="h-9" aria-hidden />;
  const min = Math.min(...known), max = Math.max(...known);
  const x = (i: number) => (i / (values.length - 1)) * 100;
  const y = (v: number) => max === min ? 18 : 32 - ((v - min) / (max - min)) * 28;
  let path = "", drawing = false, last = "";
  values.forEach((v, i) => {
    if (v == null) { drawing = false; return; }
    last = `${x(i).toFixed(2)} ${y(v).toFixed(2)}`;
    path += `${drawing ? "L" : "M"}${last} `;
    drawing = true;
  });
  return <svg viewBox="0 0 100 36" preserveAspectRatio="none" className="h-9 w-full overflow-visible text-chart" aria-hidden>
    <path d={path} fill="none" stroke="currentColor" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
    <path d={`M${last} l0 0`} stroke="currentColor" strokeWidth={6} strokeLinecap="round" vectorEffect="non-scaling-stroke" />
  </svg>;
}

/** Last full interval against the one before it, named so the reader knows what is compared. */
function comparison(points: Point[], metric: Metric, group: Granularity) {
  const config = METRICS[metric];
  const usable = points.filter((p) => p[metric] != null && !(config.flow && isPartial(p, group)));
  if (usable.length < 2) return null;
  const [before, after] = usable.slice(-2);
  const a = before[metric]!, b = after[metric]!;
  const change = metric === "margin_pct" || a === 0 ? b - a : (100 * (b - a)) / a;
  const text = metric === "margin_pct" ? `${numberFormat(Math.abs(change))} pts` : a === 0 ? config.axis(Math.abs(change)) : percent(Math.abs(change));
  const trend = Math.abs(change) < 0.05 ? "flat" : change > 0 ? "up" : "down";
  return { trend, good: trend === "flat" ? null : (trend === "up") !== !!config.lowerIsBetter, text,
    label: comparisonLabel(after.start, before.start, group, points.indexOf(after) - points.indexOf(before) === 1) };
}

function Change({ points, metric, group }: { points: Point[]; metric: Metric; group: Granularity }) {
  const c = comparison(points, metric, group);
  if (!c) return <p className="text-[12px] text-ink-3">Sin dos intervalos completos para comparar</p>;
  const tone = c.good == null ? "text-ink-3" : c.good ? "text-success" : "text-rejection";
  return <p className="flex flex-wrap items-baseline gap-x-1.5 text-[12px]">
    <span className={`figure font-semibold ${tone}`}>{c.trend === "up" ? "▲" : c.trend === "down" ? "▼" : "="}<span className="sr-only">{c.trend === "up" ? "Sube" : c.trend === "down" ? "Baja" : "Sin cambio"}</span> {c.trend === "flat" ? "Sin cambio" : c.text}</span>
    <span className="text-ink-3">{c.label}</span>
  </p>;
}

function Figures({ data, group }: { data: Overview; group: Granularity }) {
  const s = data.summary;
  const points = data.series[group] ?? [];
  const cards: { metric: Metric; title: string; value: string; full?: string; detail: string; icon: string; color: string }[] = [
    { metric: "sales_cop", title: "Ventas netas", value: shortCurrencyFormat(s.sales_cop), full: currencyFormat(s.sales_cop), detail: `${currencyFormat(s.sales_cop)} facturados`, icon: "receivables", color: "blue" },
    { metric: "margin_pct", title: "Margen bruto", value: valueLabel(s.margin_pct, true), detail: `${shortCurrencyFormat(s.gross_profit_cop)} de utilidad bruta`, icon: "margin", color: "green" },
    { metric: "active_customers", title: "Clientes activos", value: valueLabel(s.active_customers), detail: s.total_customers ? `De ${numberFormat(s.total_customers)} registrados · ${percent((100 * s.active_customers) / s.total_customers)}` : "Compradores únicos del período", icon: "customers", color: "blue" },
    { metric: "stock_products", title: "Productos en stock", value: valueLabel(s.stock_products), detail: `${valueLabel(s.stock_units)} unidades al cierre`, icon: "stock", color: "cyan" },
    { metric: "inactive_products", title: "Productos sin ventas", value: valueLabel(s.inactive_products), detail: `${data.inactive_months} ${data.inactive_months === 1 ? "mes" : "meses"} sin vender · ${valueLabel(s.inactive_stock_products)} con stock`, icon: "clock", color: "pink" },
  ];
  return <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">{cards.map((card) => {
    const flow = METRICS[card.metric].flow;
    return <div key={card.metric} className="surface flex min-w-0 flex-col p-4 sm:p-5">
      <dt className="flex items-center justify-between gap-2 text-[13px] font-medium text-ink-2">{card.title}<span className={`grid size-8 shrink-0 place-items-center rounded-lg color-${card.color}`}><Icon name={card.icon} size={16} /></span></dt>
      <dd className="mt-2 font-display text-[28px] leading-none font-semibold tracking-[-0.04em] text-ink" title={card.full}>{card.value}</dd>
      <dd className="mt-2 min-h-5"><Change points={points} metric={card.metric} group={group} /></dd>
      <dd className="mt-2"><Sparkline values={points.filter((p) => !(flow && isPartial(p, group))).map((p) => p[card.metric])} /></dd>
      <dd className="mt-2 text-[12px] leading-snug text-ink-3">{card.detail}</dd>
    </div>;
  })}</dl>;
}

function Trend({ data, metric, group, kind = "line", wide = false }: {
  data: Overview; metric: Metric; group: Granularity; kind?: "line" | "bar"; wide?: boolean;
}) {
  const [override, setOverride] = useState<Granularity | "global">("global");
  const selected = override === "global" ? group : override;
  const config = METRICS[metric];
  const title = config.title;
  const subtitle = metric === "inactive_products" ? `Sin ventas en los ${data.inactive_months} meses anteriores a cada cierre.` : config.subtitle;
  const points = data.series[selected] ?? [];
  const percentage = metric === "margin_pct";
  const rows = points.map((p, i) => {
    const partial = config.flow && isPartial(p, selected);
    const nearPartial = config.flow && [points[i - 1], p, points[i + 1]].some((q) => q && isPartial(q, selected));
    return { ...p, partial, solid: partial ? null : p[metric], dashed: nearPartial ? p[metric] : null };
  });
  const values = points.map((p) => p[metric]).filter((v): v is number => v != null);
  const available = values.length > 0 && (metric !== "sales_cop" || values.some((v) => v > 0));
  const flat = Math.min(...values) === Math.max(...values);
  const hasPartial = rows.some((r) => r.partial);
  const label = (iso: string) => intervalLabel(iso, selected);
  const tooltip = ({ active, payload }: { active?: boolean; payload?: readonly { payload?: unknown }[] }) => {
    const point = payload?.[0]?.payload as (typeof rows)[number] | undefined;
    if (!active || !point) return null;
    const value = point[metric];
    return <div className="rounded-xl border border-line bg-paper p-3 text-[12px] shadow-md">
      <p className="figure text-[14px] font-semibold text-ink">{value == null ? "Sin datos" : config.format(value)}</p>
      <p className="mt-1 text-ink-3">{shortDateFormat(point.start)} – {shortDateFormat(point.end)}{point.partial ? " · intervalo parcial" : ""}</p>
      {(metric === "sales_cop" || percentage) && <p className="figure mt-1 text-ink-2">Utilidad bruta {currencyFormat(point.gross_profit_cop)}<br />{percentage ? `Ventas ${currencyFormat(point.sales_cop)}` : `Margen ${valueLabel(point.margin_pct, true)}`}</p>}
      {metric === "stock_products" && <p className="figure mt-1 text-ink-2">{valueLabel(point.stock_units)} unidades al cierre</p>}
    </div>;
  };
  const axes = <>
    <CartesianGrid vertical={false} stroke="var(--line-soft)" />
    <XAxis dataKey="start" tickFormatter={label} tick={{ fill: "var(--ink-3)", fontSize: 11 }} tickLine={false} axisLine={{ stroke: "var(--line)" }} minTickGap={28} />
    <YAxis width={metric === "sales_cop" ? 76 : 50} tickFormatter={(v: number) => config.axis(v)} allowDecimals={percentage}
      domain={kind === "bar" || flat ? [0, "auto"] : ["auto", "auto"]} tick={{ fill: "var(--ink-3)", fontSize: 11 }} tickLine={false} axisLine={false} />
  </>;
  return <section id={`tendencia-${metric}`} className={`surface min-w-0 scroll-mt-28 p-5 ${wide ? "xl:col-span-2" : ""}`} aria-label={title}>
    <header className="flex flex-wrap items-start justify-between gap-3">
      <div className="min-w-0 flex-1 basis-48"><h3 className="font-display text-[17px] font-semibold tracking-tight">{title}</h3><p className="mt-1 text-[12px] text-ink-3">{subtitle}</p></div>
      <select aria-label={`Granularidad: ${title}`} value={override} onChange={(e) => setOverride(e.target.value as Granularity | "global")}
        className="min-h-9 max-w-full rounded-lg border border-line bg-paper px-2 text-[12px] text-ink-2">
        <option value="global">Global · {GRANULARITIES[group].name}</option>
        {Object.entries(GRANULARITIES).map(([value, g]) => <option key={value} value={value}>{g.name}</option>)}
      </select>
    </header>
    <div className={`mt-4 w-full min-w-0 ${kind === "bar" ? "h-64" : "h-52"}`} role="img" aria-label={`${title}, agrupación ${GRANULARITIES[selected].name.toLowerCase()}. Valores disponibles en Ver datos del gráfico.`}>
      {available ? <ResponsiveContainer width="100%" height="100%">
        {kind === "bar" ? <BarChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }} accessibilityLayer>
          {axes}
          <Tooltip isAnimationActive={false} cursor={{ fill: "var(--line-soft)" }} content={tooltip} />
          <Bar dataKey={metric} radius={[4, 4, 0, 0]} maxBarSize={44} isAnimationActive={false}>
            {rows.map((r) => <Cell key={r.start} fill="var(--chart)" fillOpacity={r.partial ? 0.35 : 1} />)}
          </Bar>
        </BarChart> : <LineChart data={rows} margin={{ top: 12, right: 14, bottom: 0, left: 0 }} accessibilityLayer>
          {axes}
          <Tooltip isAnimationActive={false} cursor={{ stroke: "var(--line)" }} content={tooltip} />
          {hasPartial && <Line type="linear" dataKey="dashed" stroke="var(--chart)" strokeWidth={2} strokeDasharray="4 4" dot={points.length < 20 ? { r: 3, fill: "var(--paper)", stroke: "var(--chart)", strokeWidth: 1.5 } : false}
            activeDot={false} connectNulls={false} isAnimationActive={false} />}
          <Line type="linear" dataKey="solid" stroke="var(--chart)" strokeWidth={2} dot={points.length < 20 ? { r: 3, fill: "var(--chart)", strokeWidth: 0 } : false}
            activeDot={{ r: 5, stroke: "var(--paper)", strokeWidth: 2 }} connectNulls={false} isAnimationActive={false} />
        </LineChart>}
      </ResponsiveContainer> : <div className="flex h-full items-center justify-center rounded-xl bg-desk/60 p-5 text-center text-[13px] text-ink-3">{percentage || metric === "sales_cop" ? "Sin ventas facturadas en este período." : "Sin historia suficiente para mostrar este gráfico."}</div>}
    </div>
    {available && hasPartial && <p className="mt-2 text-[11px] text-ink-3">{kind === "bar" ? "Barra clara" : "Tramo punteado"}: intervalo incompleto por el borde del período; no es comparable con uno completo.</p>}
    <details className="mt-3 border-t border-line-soft pt-3 text-[12px] text-ink-3">
      <summary className="cursor-pointer font-medium">Ver datos del gráfico · {GRANULARITIES[selected].name}</summary>
      <div className="mt-3 max-h-52 overflow-auto"><table className="w-full text-left"><caption className="sr-only">{title}</caption>
        <thead><tr><th className="p-2">Intervalo</th><th className="p-2 text-right">{config.column}</th></tr></thead>
        <tbody>{rows.map((p) => <tr key={p.start} className="border-t border-line-soft"><td className="p-2">{shortDateFormat(p.start)} – {shortDateFormat(p.end)}{p.partial ? " (parcial)" : ""}</td><td className="figure p-2 text-right">{metric === "sales_cop" ? currencyFormat(p.sales_cop) : valueLabel(p[metric], percentage)}</td></tr>)}</tbody>
      </table></div>
    </details>
  </section>;
}

function InactiveProducts({ data }: { data: Overview }) {
  const [query, setQuery] = useState("");
  const [stockOnly, setStockOnly] = useState(false);
  const [page, setPage] = useState(0);
  const normalize = (value: string) => value.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  const products = data.inactive_products.filter((p) => (!stockOnly || (p.stock_units ?? 0) > 0) && normalize(`${p.sku} ${p.name} ${p.line}`).includes(normalize(query)));
  const pages = Math.max(1, Math.ceil(products.length / 8));
  const currentPage = Math.min(page, pages - 1);
  const available = data.summary.inactive_products != null;
  const empty = available && !data.inactive_products.length;
  return <section className="surface overflow-hidden" aria-labelledby="inactive-products">
    <header className="flex flex-wrap items-center justify-between gap-4 p-5">
      <div><h2 id="inactive-products" className="font-display text-[19px] font-semibold tracking-tight">Productos sin una sola venta</h2>
        <p className="mt-1 text-[13px] text-ink-3">Sin unidades facturadas del {shortDateFormat(data.inactive_since)} al {shortDateFormat(data.end)}.</p></div>
      {!empty && <div className="rounded-xl bg-amber-soft px-4 py-2"><p className="text-[11px] font-semibold text-amber-ink">Capital en stock sin ventas</p><p className="figure mt-0.5 text-[18px] font-semibold text-amber-ink">{data.summary.inactive_stock_value_cop == null ? "Sin datos" : currencyFormat(data.summary.inactive_stock_value_cop)}</p></div>}
    </header>
    {empty ? <p className="flex items-center gap-2 border-t border-line-soft px-5 py-4 text-[13px] text-ink-2"><span className="grid size-6 place-items-center rounded-full bg-success-soft text-success"><Icon name="check" size={14} /></span>Todos los productos registraron ventas durante esta ventana.</p> : <>
      <div className="flex flex-wrap items-center gap-4 border-t border-line-soft px-5 py-3">
        <label className="min-w-0 flex-1 basis-56"><span className="sr-only">Buscar producto sin ventas</span><input type="search" placeholder="Buscar por producto, SKU o línea…" value={query} onChange={(e) => { setQuery(e.target.value); setPage(0); }} className={`${FIELD} mt-0 w-full text-[13px]`} /></label>
        <label className="flex items-center gap-2 text-[13px] text-ink-2"><input type="checkbox" checked={stockOnly} onChange={(e) => { setStockOnly(e.target.checked); setPage(0); }} className="size-4 accent-accent" />Solo con stock</label>
      </div>
      {!available ? <p className="px-5 pb-6 text-[13px] text-ink-3">No hay historia suficiente para evaluar {data.inactive_months} meses completos sin ventas.</p>
        : !products.length ? <p className="px-5 pb-6 text-[13px] text-ink-3">Ningún producto coincide con estos filtros.</p>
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
    </>}
  </section>;
}

function SectionHeading({ id, title, children }: { id: string; title: string; children?: ReactNode }) {
  return <div className="flex flex-wrap items-end justify-between gap-2"><h2 id={id} className="font-display text-[19px] font-semibold tracking-tight">{title}</h2>{children && <p className="text-[12px] text-ink-3">{children}</p>}</div>;
}

/** Commercial view: the period scopes every figure, chart and table below the toolbar. */
export function DashboardMetrics({ data, granularity, explicitGranularity, period }: {
  data: Overview; granularity: Granularity; explicitGranularity: boolean; period: string;
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [group, setGroup] = useState(granularity);
  const [explicit, setExplicit] = useState(explicitGranularity);
  const chooseGroup = (value: Granularity) => {
    setGroup(value);
    setExplicit(true);
    const params = new URLSearchParams(window.location.search);
    params.set("granularity", value);
    window.history.replaceState(null, "", `?${params}`);
  };
  const apply = ({ period, start, end, inactive }: Filters) => {
    const params = new URLSearchParams({ period, start, end, inactive_months: String(inactive) });
    // Without an explicit choice, the grouping follows the length of the new range.
    if (explicit) params.set("granularity", group);
    startTransition(() => router.push(`/dashboard?${params}`, { scroll: false }));
  };
  return <div className="space-y-6">
    <Toolbar data={data} period={period} group={group} pending={pending} onGroup={chooseGroup} onApply={apply} />
    <div className="space-y-6 transition-opacity duration-200" style={{ opacity: pending ? 0.55 : 1 }} aria-busy={pending}>
      <section aria-labelledby="business-metrics" className="space-y-4">
        <SectionHeading id="business-metrics" title="La operación en cifras">{shortDateFormat(data.start)} – {shortDateFormat(data.end)} · COP · variación por {GRANULARITIES[group].short.toLowerCase()}</SectionHeading>
        <Figures data={data} group={group} />
      </section>
      <section aria-labelledby="business-trends" className="space-y-4">
        <SectionHeading id="business-trends" title="Evolución del negocio">Pasa el cursor sobre un gráfico para ver el detalle</SectionHeading>
        <div className="grid gap-4 xl:grid-cols-2">
          <Trend data={data} metric="sales_cop" group={group} kind="bar" wide />
          <Trend data={data} metric="active_customers" group={group} />
          <Trend data={data} metric="margin_pct" group={group} />
          <Trend data={data} metric="stock_products" group={group} />
          <Trend data={data} metric="inactive_products" group={group} />
        </div>
      </section>
      <InactiveProducts data={data} />
      <details className="rounded-xl border border-line bg-paper px-5 py-3 text-[12px] text-ink-3"><summary className="cursor-pointer font-semibold text-ink-2">Cómo se calculan estas cifras</summary><ul className="mt-3 list-disc space-y-2 pl-4">{data.notes.map((note) => <li key={note}>{note}</li>)}</ul></details>
    </div>
  </div>;
}

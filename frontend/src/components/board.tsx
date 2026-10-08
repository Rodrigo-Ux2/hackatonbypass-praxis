import Link from "next/link";
import type { ReactNode } from "react";

import { Bars, type Bar } from "@/components/bars";
import { Icon } from "@/components/icon";
import { Severity } from "@/components/labels";
import { api, ApiFailure, type Alert, type ReplenishmentControl, type ReceivablesControl, type MarginControl,
  type WeeklyControl } from "@/lib/api";
import { exposures } from "@/lib/digest";
import { count, shortDateFormat, numberFormat, currencyFormat, shortCurrencyFormat } from "@/lib/format";
import { MODULES, moduleOf, pending } from "@/lib/sections";

/** Single-hue ordinal ramp for receivables aging (validated: monotonic, visible steps). */
const AGING_RAMP = ["#79a9cc", "#4a87b6", "#1f679b", "#003f63"];
/** Contrast gray for what is within policy: what does not comply goes in the status color. */
const CONTEXT = "#7d8a94";
const SEVERITY = ["critical", "high", "medium", "low"];

function Card({ title, question, link, children, footer }: {
  title: string; question: string; link?: string; children: ReactNode; footer?: ReactNode;
}) {
  return (
    <section className="surface flex flex-col p-5" aria-label={title}>
      <header className="mb-4 flex items-start justify-between gap-3">
        <div>
          <h3 className="font-display text-[17px] font-semibold tracking-tight">{title}</h3>
          <p className="mt-0.5 text-[13px] text-ink-3">{question}</p>
        </div>
        {link && <Link href={link} className="shrink-0 text-[12px] font-semibold text-accent hover:underline">Ver detalle →</Link>}
      </header>
      <div className="flex-1">{children}</div>
      {footer && <div className="mt-4 border-t border-line-soft pt-3 text-[13px] text-ink-2">{footer}</div>}
    </section>
  );
}

function Unavailable({ title, error }: { title: string; error: unknown }) {
  const message = error instanceof ApiFailure ? error.message : "No se pudo conectar con la API de Centinela.";
  return <Card title={title} question="Sin datos en este momento"><p className="text-[13px] text-rejection">{message}</p></Card>;
}

/** Money at stake per module, largest first; each exposure counts once. */
function moneyByArea(alerts: Alert[]) {
  const byArea = new Map<string, number>();
  for (const e of exposures(alerts).values()) {
    const area = moduleOf(e.type)?.href;
    if (area) byArea.set(area, (byArea.get(area) ?? 0) + e.amount);
  }
  return MODULES.filter((m) => (byArea.get(m.href) ?? 0) > 0).map((m) => ({ module: m, amount: byArea.get(m.href)! }))
    .sort((a, b) => b.amount - a.amount);
}

/** The figure that opens the board: money at stake across all open alerts, each exposure once. */
export function MoneyAtStake({ alerts }: { alerts: Alert[] }) {
  const total = [...exposures(alerts).values()].reduce((s, e) => s + e.amount, 0);
  const inInbox = [...exposures(alerts.filter((a) => a.inbox === "inbox")).values()].reduce((s, e) => s + e.amount, 0);
  const losses = alerts.filter(pending).filter((a) => a.impact.impact_type === "realized_loss")
    .reduce((s, a) => s + (a.impact.amount_cop ?? 0), 0);
  const areas = moneyByArea(alerts);
  return (
    <section className="surface flex flex-col justify-between p-6" aria-labelledby="dinero-en-juego">
      <div>
        <p id="dinero-en-juego" className="eyebrow">Dinero en juego</p>
        <p className="mt-3 font-display text-[44px] leading-none font-semibold tracking-[-0.05em] sm:text-[52px]">{currencyFormat(total)}</p>
        <p className="mt-3 max-w-[46ch] text-[13px] leading-relaxed text-ink-3">
          Exposición de las alertas abiertas, contada una sola vez. Es dinero en riesgo o recuperable, no pérdida.
        </p>
        <div className="mt-6">
          <p className="flex justify-between text-[12px] text-ink-2"><span>Parte que espera tu decisión</span>
            <span className="figure font-semibold text-ink">{total ? numberFormat((100 * inInbox) / total) : 0} %</span></p>
          {/* Gauge: the track is a lighter tone of the same ramp as the fill. */}
          <div className="mt-1.5 h-2.5 overflow-hidden rounded-full bg-navy-soft" role="img"
            aria-label={`${currencyFormat(inInbox)} de ${currencyFormat(total)} esperan tu decisión`}>
            <div className="h-full rounded-full bg-chart" style={{ width: `${total ? (100 * inInbox) / total : 0}%` }} />
          </div>
          <p className="mt-2 text-[12px] text-ink-3">El resto son avisos de seguimiento (Digest) que no piden una decisión hoy.</p>
        </div>
        {areas.length > 0 && <div className="mt-6">
          <p className="text-[12px] font-medium text-ink-2">Dónde está, por área</p>
          {/* Every amount is written next to its bar: the bars only help compare at a glance. */}
          <ul className="mt-2 space-y-1">{areas.map(({ module: m, amount }) => <li key={m.href}>
            <Link href={m.href} className="grid grid-cols-[minmax(0,8.5rem)_minmax(0,1fr)_auto] items-center gap-3 rounded-md py-1 text-[12px] no-underline hover:bg-desk/70">
              <span className="truncate text-ink-2">{m.name}</span>
              <span aria-hidden className="h-2 rounded-full bg-navy-soft"><span className="block h-full rounded-full bg-chart" style={{ width: `${Math.max(2, (100 * amount) / areas[0].amount)}%` }} /></span>
              <span className="figure text-right font-semibold text-ink" title={currencyFormat(amount)}>{shortCurrencyFormat(amount)}</span>
            </Link>
          </li>)}</ul>
        </div>}
      </div>
      <dl className="mt-5 grid grid-cols-2 gap-4 border-t border-line-soft pt-4">
        <div><dt className="text-[12px] text-ink-3">Pide tu decisión</dt><dd className="mt-1 font-display text-[20px] font-semibold">{currencyFormat(inInbox)}</dd></div>
        <div><dt className="text-[12px] text-ink-3">Pérdida ya facturada</dt><dd className="mt-1 font-display text-[20px] font-semibold">{currencyFormat(losses)}</dd></div>
      </dl>
    </section>
  );
}

type Pending = { alert: Alert; action: string; tone: string };

/** What awaits the user, in order: decide proposals, review analyses that did not conclude, read reports. */
export function Attention({ alerts }: { alerts: Alert[] }) {
  const open = alerts.filter(pending);
  const bySeverity = (a: Alert, b: Alert) =>
    SEVERITY.indexOf(a.severity) - SEVERITY.indexOf(b.severity) || (b.impact.amount_cop ?? 0) - (a.impact.amount_cop ?? 0);
  const decide = open.filter((a) => a.status === "proposal").sort(bySeverity);
  const review = open.filter((a) => a.status === "error" || a.status === "insufficient_evidence").sort(bySeverity);
  const read = open.filter((a) => a.type === "sale_below_cost" && a.status === "new").sort(bySeverity);
  const inAnalysis = open.filter((a) => a.status === "in_analysis").length;
  const list_price: Pending[] = [
    ...decide.map((alert) => ({ alert, action: "Decidir", tone: "bg-navy-soft text-navy" })),
    ...review.map((alert) => ({ alert, action: "Revisar análisis", tone: "bg-amber-soft text-amber-ink" })),
    ...read.map((alert) => ({ alert, action: "Leer informe", tone: "bg-rejection-soft text-rejection" })),
  ];
  return (
    <section className="surface flex flex-col overflow-hidden" aria-labelledby="attention">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line-soft px-5 py-4">
        <div>
          <h2 id="attention" className="font-display text-[19px] font-semibold tracking-tight">Necesita tu atención</h2>
          <p className="mt-0.5 text-[12px] text-ink-3">
            {count(decide.length, "propuesta lista", "propuestas listas")} para decidir
            {review.length > 0 && ` · ${count(review.length, "análisis", "análisis")} por revisar`}
            {inAnalysis > 0 && ` · ${numberFormat(inAnalysis)} en análisis por los agentes`}
          </p>
        </div>
        <Link href="/bandeja" className="text-[12px] font-semibold text-accent hover:underline">Ir a la Bandeja →</Link>
      </header>
      {list_price.length ? (
        <ul className="divide-y divide-line-soft">
          {list_price.slice(0, 6).map(({ alert: a, action, tone }) => (
            <li key={a.alert_id}>
              <Link href={`/bandeja/${a.alert_id}`} className="flex items-center gap-3 px-5 py-3 no-underline hover:bg-desk/60">
                <span className={`shrink-0 rounded-full px-2 py-0.5 text-center text-[11px] font-semibold sm:w-28 ${tone}`}>{action}</span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-[14px] font-semibold text-ink">{a.title}</span>
                  <span className="mt-0.5 block text-[12px] text-ink-3">{moduleOf(a.type)?.name ?? "Otros avisos"} · {a.entity.label}</span>
                </span>
                <span className="figure hidden text-right text-[13px] font-semibold text-ink sm:block">{shortCurrencyFormat(a.impact.amount_cop ?? 0)}</span>
                <Severity level={a.severity} />
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <div className="flex flex-1 flex-col items-center justify-center px-5 py-10 text-center">
          <span className="grid size-11 place-items-center rounded-full bg-accent-soft text-accent"><Icon name="check" /></span>
          <p className="mt-3 text-[14px] font-semibold">Nada espera tu decisión</p>
          <p className="mt-1 text-[13px] text-ink-3">{inAnalysis ? `Los agentes analizan ${count(inAnalysis, "caso")}.` : "Las próximas propuestas aparecerán aquí."}</p>
        </div>
      )}
      {list_price.length > 6 && <p className="border-t border-line-soft px-5 py-2.5 text-[12px] text-ink-3">Y {numberFormat(list_price.length - 6)} más en la Bandeja.</p>}
    </section>
  );
}

/** Where is the money? One bar per area with its money at stake; the invoiced loss goes separately. */
export function MoneyByArea({ alerts }: { alerts: Alert[] }) {
  const bars: Bar[] = moneyByArea(alerts).map(({ module: m, amount }) => ({ key: m.href, label: m.name, value: amount,
    text: shortCurrencyFormat(amount), detail: currencyFormat(amount), link: m.href }));
  return (
    <Card title="Dinero en juego por área" question="¿Dónde está el dinero en riesgo o recuperable?">
      {bars.length ? <Bars title="Área" unit="Dinero en juego" bars={bars} />
        : <p className="text-[13px] text-ink-3">Ninguna área tiene dinero en juego en este corte.</p>}
    </Card>
  );
}

/** How old is the debt? Overdue balance per aging bucket (FIN-POL-004). */
export async function ReceivablesByAging() {
  const title = "Cartera vencida por antigüedad";
  let control: ReceivablesControl;
  try { control = await api<ReceivablesControl>("/receivables/control"); } catch (error) { return <Unavailable title={title} error={error} />; }
  const names: Record<string, string> = { "1_15": "1 a 15 días", "16_30": "16 a 30 días", "31_60": "31 a 60 días", over_60: "Más de 60 días" };
  const bars: Bar[] = control.buckets.filter((t) => t.bucket in names).map((t, i) => ({
    key: t.bucket, label: names[t.bucket], value: t.balance_cop, text: shortCurrencyFormat(t.balance_cop),
    detail: `${currencyFormat(t.balance_cop)} · ${count(t.invoices, "factura")} · ${count(t.customers, "cliente")}`,
    color: AGING_RAMP[i] }));
  return (
    <Card title={title} question="¿Cuánto nos deben y hace cuánto venció?" link="/cartera"
      footer={<>Vencido total <b className="figure text-ink">{currencyFormat(control.total_overdue_cop)}</b> · {count(control.customers_over_15, "cliente")} con más de 15 días · {count(control.customers_over_credit_limit, "cliente")} sobre su cupo</>}>
      <Bars title="Antigüedad" unit="Saldo vencido" bars={bars} />
    </Card>
  );
}

/** Which lines are losing profitability? 28-day margin of each line against the OPE-POL-007 minimum. */
export async function MarginByLine() {
  const title = "Margen por línea frente al mínimo";
  let control: MarginControl;
  try { control = await api<MarginControl>("/margin/control"); } catch (error) { return <Unavailable title={title} error={error} />; }
  const percentage = (v: number) => `${numberFormat(v)} %`;
  const bars: Bar[] = control.lines.filter((l) => l.margin_28d_pct != null)
    .map((l) => {
      const low = l.margin_28d_pct! < l.min_margin_pct;
      return { key: l.line, label: l.line, value: l.margin_28d_pct!, text: percentage(l.margin_28d_pct!),
        mark: { value: l.min_margin_pct, text: `Mínimo ${percentage(l.min_margin_pct)}` },
        color: low ? "var(--rejection)" : CONTEXT, status: low ? "Bajo mínimo" : undefined,
        detail: l.month_lost_margin_cop ? `Margen perdido ${currencyFormat(l.month_lost_margin_cop)} al mes` : undefined,
        link: "/margen" };
    })
    .sort((a, b) => (a.value - a.mark.value) - (b.value - b.mark.value));
  const overdue = control.reviews.filter((r) => r.status === "overdue");
  const reviewsLost = overdue.reduce((s, r) => s + (r.month_lost_margin_cop ?? 0), 0);
  return (
    <Card title={title} question="¿Qué líneas venden por debajo del margen que exige la política?" link="/margen"
      footer={overdue.length
        ? <>{count(overdue.length, "revisión de precio vencida", "revisiones de precio vencidas")} tras alzas de costo: <b className="figure text-ink">{currencyFormat(reviewsLost)}</b> de margen perdido al mes</>
        : "Sin revisiones de precio vencidas."}>
      <Bars title="Línea" unit="Margen 28 días" bars={bars} markLegend="Margen mínimo de OPE-POL-007" />
    </Card>
  );
}

/** Which customers can we lose and how much are they worth? Those with the highest exposure among those who stopped buying. */
export function ChurningCustomers({ alerts }: { alerts: Alert[] }) {
  const leak = alerts.filter(pending).filter((a) => a.type === "churning_customer")
    .sort((a, b) => (b.impact.amount_cop ?? 0) - (a.impact.amount_cop ?? 0));
  const bars: Bar[] = leak.slice(0, 6).map((a) => ({
    key: a.alert_id, label: a.entity.label, value: a.impact.amount_cop ?? 0, text: shortCurrencyFormat(a.impact.amount_cop ?? 0),
    detail: a.title, link: `/bandeja/${a.alert_id}` }));
  return (
    <Card title="Clientes en riesgo de fuga" question="¿Qué clientes dejaron de comprar y cuánto venden al mes?" link="/churn"
      footer={<>{count(leak.length, "cliente")} con señales de fuga · se muestran los de mayor exposición</>}>
      {bars.length ? <Bars title="Cliente" unit="Ventas en riesgo (30 días)" bars={bars} />
        : <p className="text-[13px] text-ink-3">Ningún cliente muestra señales de fuga en este corte.</p>}
    </Card>
  );
}

function Figure({ title, value, detail, link, alert }: { title: string; value: string; detail: string; link: string; alert: boolean }) {
  return (
    <Link href={link} className="surface group block p-5 no-underline hover:border-accent/40">
      <p className="flex items-center justify-between text-[13px] font-medium text-ink-2">{title}
        <Icon name="arrow" size={14} className="text-ink-3 transition-transform group-hover:translate-x-1" /></p>
      <p className={`mt-2 font-display text-[28px] leading-tight font-semibold tracking-[-0.03em] ${alert ? "text-ink" : "text-ink-2"}`}>{value}</p>
      <p className="mt-1 text-[12px] text-ink-3">{detail}</p>
    </Link>
  );
}

/** What is a single number needs no chart: discounts, stockouts and below-cost sales. */
export async function OperationFigures({ alerts }: { alerts: Alert[] }) {
  const [discounts, risk] = await Promise.all([
    api<WeeklyControl>("/discounts/control").catch(() => null),
    api<ReplenishmentControl>("/inventory/risk").catch(() => null),
  ]);
  const sales = alerts.filter(pending).filter((a) => a.type === "sale_below_cost");
  const loss = sales.reduce((s, a) => s + (a.impact.amount_cop ?? 0), 0);
  const excess = discounts?.salespeople.reduce((s, v) => s + (v.discount_excess_cop ?? 0), 0) ?? 0;
  const severe = risk?.rows.filter((f) => f.status === "critical" || f.status === "in_danger") ?? [];
  const firstStockout = severe.map((f) => f.estimated_stockout_date).filter((f): f is string => !!f).sort()[0];
  const riskSales = severe.reduce((s, f) => s + (f.sales_in_risk_cop ?? 0), 0);
  return (
    <div className="grid gap-4 md:grid-cols-3">
      <Figure title="Descuentos sobre el tope" link="/descuentos" alert={(discounts?.not_pass ?? 0) > 0}
        value={discounts ? `${discounts.not_pass} de ${discounts.pass_ + discounts.not_pass} vendedores` : "No disponible"}
        detail={discounts ? `Semana al ${shortDateFormat(discounts.end_week)} · exceso ${currencyFormat(excess)}` : "No se pudo consultar el control."} />
      <Figure title="Quiebre de stock" link="/inventario" alert={severe.length > 0}
        value={risk ? count(severe.length, "SKU en peligro", "SKU en peligro") : "No disponible"}
        detail={risk ? (firstStockout ? `Primer quiebre ${shortDateFormat(firstStockout)} · ventas en riesgo ${currencyFormat(riskSales)}` : "Todo con cobertura suficiente.")
          : "No se pudo consultar el control."} />
      <Figure title="Ventas bajo costo" link="/ventas-bajo-costo" alert={loss > 0}
        value={currencyFormat(loss)} detail={sales.length ? `Pérdida ya facturada en ${count(sales.length, "aviso")}` : "Sin ventas bajo costo abiertas."} />
    </div>
  );
}

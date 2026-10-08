import Link from "next/link";
import type { ReactNode } from "react";
import { Icon } from "@/components/icon";
import { api, type Alert, type DashboardOverview, type MarginControl, type ReceivablesControl, type ReplenishmentControl, type WeeklyControl } from "@/lib/api";
import { currencyFormat, numberFormat, shortDateFormat } from "@/lib/format";
import { MODULES, pending } from "@/lib/sections";

function Frame({ busy, children }: { busy?: boolean; children: ReactNode }) {
  return <section id="modulos" aria-labelledby="areas" aria-busy={busy} className="scroll-mt-6 space-y-4">
    <div className="flex flex-wrap items-end justify-between gap-2"><div><h2 id="areas" className="font-display text-[19px] font-semibold tracking-tight">Los 6 módulos, de un vistazo</h2><p className="mt-0.5 text-[12px] text-ink-3">Cada control conserva su ventana de política, indicada en la tarjeta.</p></div></div>
    <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">{children}</div>
  </section>;
}

export function ModulesLoading() {
  return <Frame busy>{MODULES.map((m) => <div key={m.href} className="surface p-4">
    <p className="flex items-center gap-3"><span className={`grid size-8 place-items-center rounded-lg color-${m.color}`}><Icon name={m.icon} size={16} /></span><span className="font-display text-[15px] font-semibold">{m.name}</span></p>
    <div className="mt-4 h-6 w-2/5 rounded bg-line-soft motion-safe:animate-pulse" /><div className="mt-2 h-3 w-3/5 rounded bg-line-soft motion-safe:animate-pulse" />
  </div>)}</Frame>;
}

export async function DashboardModules({ alerts, overview, connected }: { alerts: Alert[]; overview: DashboardOverview | null; connected: boolean }) {
  const [receivables, discounts, risk, margin] = await Promise.all([
    api<ReceivablesControl>("/receivables/control").catch(() => null),
    api<WeeklyControl>("/discounts/control").catch(() => null),
    api<ReplenishmentControl>("/inventory/risk").catch(() => null),
    api<MarginControl>("/margin/control").catch(() => null),
  ]);
  const active = alerts.filter(pending);
  const churn = new Set(active.filter((a) => a.type === "churning_customer").map((a) => a.entity.entity_id)).size;
  const severe = risk?.rows.filter((r) => r.status === "critical" || r.status === "in_danger") ?? [];
  const lowMargin = margin?.lines.filter((line) => line.margin_28d_pct != null && line.margin_28d_pct < line.min_margin_pct).length;
  const figures = {
    "/churn": { value: connected ? numberFormat(churn) : "Sin datos", label: "clientes en riesgo de fuga", detail: "Casos pendientes en el corte vigente" },
    "/cartera": { value: receivables ? currencyFormat(receivables.total_overdue_cop) : "Sin datos", label: "cartera vencida", detail: receivables ? `Al ${shortDateFormat(receivables.cutoff_date)}` : "Control de cartera no disponible" },
    "/descuentos": { value: discounts ? `${discounts.not_pass} / ${discounts.pass_ + discounts.not_pass}` : "Sin datos", label: "vendedores fuera de política", detail: discounts ? `Semana al ${shortDateFormat(discounts.end_week)}` : "Control semanal no disponible" },
    "/ventas-bajo-costo": { value: overview ? currencyFormat(overview.summary.below_cost_loss_cop) : "Sin datos", label: "pérdida en ventas facturadas", detail: overview ? `${shortDateFormat(overview.start)} – ${shortDateFormat(overview.end)}` : "Sin ventas disponibles para el período" },
    "/margen": { value: lowMargin == null ? "Sin datos" : numberFormat(lowMargin), label: "líneas bajo el margen mínimo", detail: margin ? `Margen de 28 días al ${shortDateFormat(margin.cutoff_date)}` : "Control de margen no disponible" },
    "/inventario": { value: risk ? numberFormat(new Set(severe.map((r) => r.sku)).size) : "Sin datos", label: "productos en riesgo de quiebre", detail: risk ? `${severe.length} combinaciones producto / bodega en peligro` : "Control de inventario no disponible" },
  };
  return <Frame>{MODULES.map((m) => {
    const n = active.filter((a) => (m.types as readonly string[]).includes(a.type)).length;
    const figure = figures[m.href];
    return <Link key={m.href} href={m.href} className="surface group flex min-w-0 flex-col p-4 no-underline transition-[border-color,transform] hover:-translate-y-0.5 hover:border-accent/40">
      <div className="flex items-center gap-3">
        <span className={`grid size-8 shrink-0 place-items-center rounded-lg color-${m.color}`}><Icon name={m.icon} size={16} /></span>
        <h3 className="min-w-0 flex-1 truncate font-display text-[15px] font-semibold">{m.name}</h3>
        {connected ? <span className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-semibold ${n ? "bg-amber-soft text-amber-ink" : "bg-success-soft text-success"}`}>{n ? `${numberFormat(n)} pendiente${n === 1 ? "" : "s"}` : "Al día"}</span>
          : <span className="shrink-0 text-[11px] text-ink-3">Sin conexión a alertas</span>}
        <Icon name="arrow" size={15} className="text-ink-3 transition-transform group-hover:translate-x-0.5" />
      </div>
      <p className="mt-3 flex flex-wrap items-baseline gap-x-2 gap-y-0.5"><span className="figure font-display text-[24px] leading-tight font-semibold tracking-[-0.03em] text-ink">{figure.value}</span><span className="text-[13px] font-medium text-ink-2">{figure.label}</span></p>
      <p className="mt-1 text-[12px] text-ink-3">{figure.detail}</p>
    </Link>;
  })}</Frame>;
}

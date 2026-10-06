import Link from "next/link";
import { Icon } from "@/components/icon";
import { api, type Alert, type DashboardOverview, type MarginControl, type ReceivablesControl, type ReplenishmentControl, type WeeklyControl } from "@/lib/api";
import { currencyFormat, numberFormat, shortDateFormat } from "@/lib/format";
import { MODULES, pending } from "@/lib/sections";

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
  return <section aria-labelledby="areas" className="space-y-4">
    <div className="flex flex-wrap items-end justify-between gap-2"><div><h2 id="areas" className="font-display text-[19px] font-semibold tracking-tight">Los 6 módulos, de un vistazo</h2><p className="mt-1 text-[12px] text-ink-3">Cada control conserva su ventana de política, indicada en la tarjeta.</p></div><span className="text-[12px] text-ink-3">Accesos a los controles</span></div>
    <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{MODULES.map((m) => {
      const n = active.filter((a) => (m.types as readonly string[]).includes(a.type)).length;
      const figure = figures[m.href];
      return <Link key={m.href} href={m.href} className="surface group min-w-0 p-5 no-underline transition-[border-color,transform] hover:-translate-y-0.5 hover:border-accent/40">
        <div className="flex items-center gap-3"><span className={`grid size-9 shrink-0 place-items-center rounded-xl color-${m.color}`}><Icon name={m.icon} size={18} /></span><h3 className="flex-1 font-display text-[16px] font-semibold">{m.name}</h3><Icon name="arrow" size={15} className="text-ink-3" /></div>
        <p className="figure mt-5 font-display text-[28px] leading-tight font-semibold tracking-[-0.03em]">{figure.value}</p><p className="mt-1 text-[13px] font-medium text-ink-2">{figure.label}</p><p className="mt-1 text-[12px] text-ink-3">{figure.detail}</p>
        <div className="mt-4 flex items-center justify-between gap-2 border-t border-line-soft pt-3 text-[12px]"><span className="text-ink-3">{connected ? `${n} pendiente${n === 1 ? "" : "s"}` : "Sin conexión a alertas"}</span><span className="font-semibold text-accent">Abrir módulo →</span></div>
      </Link>;
    })}</div>
  </section>;
}

import Link from "next/link";
import { Suspense } from "react";
import { Icon } from "@/components/icon";
import { ErrorNotice } from "@/components/control";
import { Attention, ReceivablesByAging, OperationFigures, ChurningCustomers, MoneyAtStake, MoneyByArea, MarginByLine,
  LoadingCard } from "@/components/board";
import { api, type SimulationStatus, type AlertsList } from "@/lib/api";
import { longDateFormat, numberFormat } from "@/lib/format";
import { MODULES, pending } from "@/lib/sections";

export default async function Dashboard() {
  let list_price: AlertsList | null = null;
  try { list_price = await api<AlertsList>("/alerts"); } catch { /* Navigation is kept without representing an error as zero. */ }
  const cutoff = await api<SimulationStatus>("/simulation").then((s) => s.simulated_date, () => null);
  const alerts = list_price?.alerts ?? [];
  const active = alerts.filter(pending);
  const urgent = active.filter((a) => ["critical", "high"].includes(a.severity));
  const proposals = active.filter((a) => a.status === "proposal");
  const follow_up = alerts.filter((a) => a.status === "executed" && a.episode_status !== "closed");
  const value = (n: number) => list_price ? numberFormat(n) : "—";
  const indicators = [
    { name: "Alertas pendientes", value: value(active.length), detail: "En las seis áreas del negocio", icon: "campaign", color: "blue" },
    { name: "Prioridad alta", value: value(urgent.length), detail: "Severidad alta o crítica", icon: "alert", color: "pink" },
    { name: "Propuestas listas", value: value(proposals.length), detail: "Esperando una decisión", icon: "check", color: "green" },
    { name: "En seguimiento", value: value(follow_up.length), detail: "Planes aprobados en ejecución", icon: "clock", color: "cyan" },
  ];
  return <main className="mx-auto max-w-[1600px] space-y-7 px-4 py-7 lg:px-8 xl:px-10">
    <header className="flex flex-wrap items-end justify-between gap-4">
      <div><p className="eyebrow">Vista general</p><h1 className="mt-1.5 font-display text-3xl font-semibold tracking-[-0.04em] sm:text-[34px]">El pulso de tu negocio</h1><p className="mt-2 text-[15px] text-ink-3">{cutoff ? `Datos al ${longDateFormat(cutoff)}. ` : ""}Dónde está el dinero en juego y qué espera tu decisión.</p></div>
      <Link href="/bitacora" className="inline-flex min-h-10 items-center gap-2 rounded-xl border border-line bg-paper px-4 text-[13px] font-semibold text-ink-2 hover:border-ink-3"><Icon name="clock" size={16} />Ver actividad<Icon name="arrow" size={15} /></Link>
    </header>
    {!list_price && <ErrorNotice>No se pudieron cargar las alertas. Comprueba la conexión con la API.</ErrorNotice>}
    {list_price && <div className="grid gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
      <MoneyAtStake alerts={alerts} />
      <Attention alerts={alerts} />
    </div>}
    <section aria-labelledby="problems" className="space-y-4">
      <h2 id="problems" className="font-display text-[19px] font-semibold tracking-tight">Los problemas encontrados</h2>
      <div className="grid gap-4 xl:grid-cols-2">
        {list_price && <MoneyByArea alerts={alerts} />}
        <Suspense fallback={<LoadingCard title="Cartera vencida por antigüedad" />}><ReceivablesByAging /></Suspense>
        <Suspense fallback={<LoadingCard title="Margen por línea frente al mínimo" />}><MarginByLine /></Suspense>
        {list_price && <ChurningCustomers alerts={alerts} />}
      </div>
      {list_price && <Suspense fallback={<div className="grid gap-4 md:grid-cols-3">{["Descuentos", "Quiebre de stock", "Ventas bajo costo"].map((t) => <LoadingCard key={t} title={t} />)}</div>}>
        <OperationFigures alerts={alerts} />
      </Suspense>}
    </section>
    <dl className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {indicators.map((i) => <div key={i.name} className="surface p-5"><div className="flex items-center justify-between"><dt className="text-[13px] font-medium text-ink-2">{i.name}</dt><span className={`grid size-9 place-items-center rounded-xl color-${i.color}`}><Icon name={i.icon} size={18} /></span></div><dd className="figure mt-3 font-display text-[36px] leading-none font-semibold tracking-[-0.05em]">{i.value}</dd><dd className="mt-3 text-[12px] text-ink-3">{i.detail}</dd></div>)}
    </dl>
    <section aria-labelledby="areas">
      <div className="mb-4 flex items-center justify-between"><h2 id="areas" className="font-display text-[19px] font-semibold tracking-tight">Monitoreo por área</h2><span className="text-[12px] text-ink-3">6 módulos</span></div>
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {MODULES.map((m) => {
          const n = active.filter((a) => (m.types as readonly string[]).includes(a.type)).length;
          return <Link key={m.href} href={m.href} className="surface group p-5 no-underline transition-[border-color,transform,box-shadow] duration-200 hover:-translate-y-0.5 hover:border-accent/40 hover:shadow-md hover:shadow-accent/5">
            <div className="flex items-center justify-between"><span className={`grid size-11 place-items-center rounded-xl color-${m.color}`}><Icon name={m.icon} size={22} /></span><span className={`rounded-full px-2.5 py-1 text-[11px] font-medium ${n ? "bg-desk text-ink-2" : "bg-accent-soft text-accent"}`}>{list_price ? n ? `${n} pendiente${n === 1 ? "" : "s"}` : "Sin pendientes" : "Sin conexión"}</span></div>
            <h3 className="mt-4 font-display text-[17px] font-semibold tracking-tight">{m.name}</h3><p className="mt-1.5 min-h-10 text-[13px] leading-relaxed text-ink-3">{m.description}</p>
            <div className="mt-5 flex items-center justify-between border-t border-line-soft pt-3 text-[12px]"><span className="text-ink-3">{m.label}</span><span className="flex items-center gap-1.5 font-semibold text-accent">Abrir módulo<Icon name="arrow" size={14} className="transition-transform group-hover:translate-x-1" /></span></div>
          </Link>;
        })}
      </div>
    </section>
  </main>;
}

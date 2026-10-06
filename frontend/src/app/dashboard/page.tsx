import Link from "next/link";
import { Suspense } from "react";
import { Icon } from "@/components/icon";
import { ErrorNotice } from "@/components/control";
import { Attention, MoneyAtStake, LoadingCard } from "@/components/board";
import { DashboardMetrics } from "@/components/dashboard-metrics";
import { DashboardModules } from "@/components/dashboard-modules";
import { api, ApiFailure, type SimulationStatus, type AlertsList, type DashboardOverview } from "@/lib/api";
import { longDateFormat, numberFormat } from "@/lib/format";
import { pending } from "@/lib/sections";

export default async function Dashboard({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const query = await searchParams;
  const first = (name: string) => typeof query[name] === "string" ? query[name] as string : undefined;
  const params = new URLSearchParams();
  for (const name of ["start", "end", "inactive_months"]) { const value = first(name); if (value) params.set(name, value); }
  const [list, cutoff, result] = await Promise.all([
    api<AlertsList>("/alerts").catch(() => null),
    api<SimulationStatus>("/simulation").then((s) => s.simulated_date, () => null),
    api<DashboardOverview>(`/dashboard?${params}`).then((data) => ({ data, error: null }), (error: unknown) => ({ data: null, error: error instanceof ApiFailure ? error.message : "No se pudo conectar con la API." })),
  ]);
  const overview = result.data;
  const group = first("granularity");
  const granularity = group === "day" || group === "week" || group === "quarter" ? group : "month";
  const requestedPeriod = first("period");
  const period = requestedPeriod && ["30d", "3m", "6m", "12m", "custom"].includes(requestedPeriod) ? requestedPeriod : params.has("start") || params.has("end") ? "custom" : "3m";
  const alerts = list?.alerts ?? [];
  const active = alerts.filter(pending);
  const indicators = [
    { label: "Alertas pendientes", value: active.length },
    { label: "Prioridad alta", value: active.filter((a) => ["critical", "high"].includes(a.severity)).length },
    { label: "Propuestas listas", value: active.filter((a) => a.status === "proposal").length },
    { label: "En seguimiento", value: alerts.filter((a) => a.status === "executed" && a.episode_status !== "closed").length },
  ];
  const modules = <Suspense key="dashboard-modules" fallback={<div className="grid gap-4 md:grid-cols-3">{["Clientes y cartera", "Descuentos y ventas", "Margen e inventario"].map((title) => <LoadingCard key={title} title={title} />)}</div>}>
    <DashboardModules alerts={alerts} overview={overview} connected={!!list} />
  </Suspense>;
  return <main className="mx-auto max-w-[1600px] space-y-7 px-4 py-7 lg:px-8 xl:px-10">
    <header className="flex flex-wrap items-end justify-between gap-4">
      <div><p className="eyebrow">Vista gerencial</p><h1 className="mt-1.5 font-display text-3xl font-semibold tracking-[-0.04em] sm:text-[34px]">El pulso de tu negocio</h1><p className="mt-2 text-[15px] text-ink-3">Clientes, rentabilidad e inventario para decidir con perspectiva.{cutoff ? ` Datos al ${longDateFormat(cutoff)}.` : ""}</p></div>
      <Link href="/bitacora" className="inline-flex min-h-10 items-center gap-2 rounded-xl border border-line bg-paper px-4 text-[13px] font-semibold text-ink-2 hover:border-ink-3"><Icon name="clock" size={16} />Ver actividad<Icon name="arrow" size={15} /></Link>
    </header>
    {(!list || !overview) && <ErrorNotice>{!list && "No se pudieron cargar las alertas. "}{!overview && `No se pudo cargar la vista comercial. ${result.error} `}<Link href="/dashboard" className="font-semibold underline">Restablecer y reintentar</Link></ErrorNotice>}
    {overview ? <DashboardMetrics key={`${overview.start}:${overview.end}:${overview.inactive_months}:${granularity}`} data={overview} granularity={granularity} period={period} modules={modules} /> : modules}
    <section aria-labelledby="decisions" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2"><h2 id="decisions" className="font-display text-[19px] font-semibold tracking-tight">Decisiones y seguimiento</h2><p className="text-[12px] text-ink-3">Estado de las alertas en el corte vigente</p></div>
      <dl className="surface grid grid-cols-2 gap-5 p-5 xl:grid-cols-4">{indicators.map((i) => <div key={i.label}><dt className="text-[12px] text-ink-3">{i.label}</dt><dd className="figure mt-1 font-display text-[26px] font-semibold">{list ? numberFormat(i.value) : "—"}</dd></div>)}</dl>
      {list && <div className="grid gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]"><MoneyAtStake alerts={alerts} /><Attention alerts={alerts} /></div>}
    </section>
  </main>;
}

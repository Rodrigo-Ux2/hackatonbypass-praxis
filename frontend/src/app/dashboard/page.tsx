import Link from "next/link";
import { Suspense } from "react";
import { Icon } from "@/components/icon";
import { ErrorNotice } from "@/components/control";
import { Attention, MoneyAtStake } from "@/components/board";
import { DashboardMetrics } from "@/components/dashboard-metrics";
import { DashboardModules, ModulesLoading } from "@/components/dashboard-modules";
import { api, ApiFailure, type SimulationStatus, type AlertsList, type DashboardOverview } from "@/lib/api";
import { defaultGranularity, isGranularity } from "@/lib/dashboard";
import { longDateFormat, numberFormat } from "@/lib/format";
import { pending } from "@/lib/sections";

const JUMPS = [["#decisiones", "Para decidir"], ["#modulos", "Módulos"], ["#operacion", "Operación"]] as const;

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
  return <main className="mx-auto max-w-[1600px] space-y-8 px-4 py-7 lg:px-8 xl:px-10">
    <header className="flex flex-wrap items-end justify-between gap-4">
      <div><p className="eyebrow">Vista gerencial</p><h1 className="mt-1.5 font-display text-3xl font-semibold tracking-[-0.04em] sm:text-[34px]">El pulso de tu negocio</h1><p className="mt-2 text-[15px] text-ink-3">Lo que espera tu decisión y cómo evoluciona la operación.{cutoff ? ` Datos al ${longDateFormat(cutoff)}.` : ""}</p></div>
      <nav aria-label="Secciones del dashboard" className="flex flex-wrap items-center gap-2">
        {JUMPS.map(([href, name]) => <a key={href} href={href} className="inline-flex min-h-10 items-center rounded-xl px-3 text-[13px] font-semibold text-ink-2 no-underline hover:bg-paper hover:text-ink">{name}</a>)}
        <Link href="/bitacora" className="inline-flex min-h-10 items-center gap-2 rounded-xl border border-line bg-paper px-4 text-[13px] font-semibold text-ink-2 hover:border-ink-3"><Icon name="clock" size={16} />Ver actividad<Icon name="arrow" size={15} /></Link>
      </nav>
    </header>
    {(!list || !overview) && <ErrorNotice>{!list && "No se pudieron cargar las alertas. "}{!overview && `No se pudo cargar la vista comercial. ${result.error} `}<Link href="/dashboard" className="font-semibold underline">Restablecer y reintentar</Link></ErrorNotice>}
    {list && <section id="decisiones" aria-labelledby="decisions" className="scroll-mt-6 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div><h2 id="decisions" className="font-display text-[19px] font-semibold tracking-tight">Para decidir hoy</h2><p className="mt-0.5 text-[12px] text-ink-3">Estado de las alertas en el corte vigente</p></div>
        <dl className="flex flex-wrap gap-2">{indicators.map((i) => <div key={i.label} className="flex items-baseline gap-1.5 rounded-full border border-line bg-paper px-3 py-1.5">
          <dt className="text-[12px] text-ink-3">{i.label}</dt><dd className="figure text-[14px] font-semibold text-ink">{numberFormat(i.value)}</dd>
        </div>)}</dl>
      </div>
      <div className="grid gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]"><MoneyAtStake alerts={alerts} /><Attention alerts={alerts} /></div>
    </section>}
    <Suspense key="dashboard-modules" fallback={<ModulesLoading />}>
      <DashboardModules alerts={alerts} overview={overview} connected={!!list} />
    </Suspense>
    {overview && <div id="operacion" className="scroll-mt-6">
      {/* The grouping is client state mirrored in the URL: changing it must not remount the charts. */}
      <DashboardMetrics key={`${overview.start}:${overview.end}:${overview.inactive_months}`} data={overview}
        granularity={isGranularity(group) ? group : defaultGranularity(overview.start, overview.end)} explicitGranularity={isGranularity(group)} period={period} />
    </div>}
  </main>;
}

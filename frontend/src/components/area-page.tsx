import { ErrorNotice, Indicators } from "@/components/control";
import { Icon } from "@/components/icon";
import { AreaListing } from "@/components/area-listing";
import { api, type AlertsList } from "@/lib/api";
import { numberFormat, currencyFormat } from "@/lib/format";
import { MODULES, pending } from "@/lib/sections";
import { inboxSummary } from "@/lib/digest";

export async function AreaPage({ type }: { type: "churning_customer" | "sale_below_cost" }) {
  const m = MODULES.find((m) => m.type === type)!;
  const belowCost = type === "sale_below_cost";
  let list_price: AlertsList | null = null;
  try { list_price = await api<AlertsList>(`/alerts?type=${type}`); } catch { /* Error visible below. */ }
  const alerts = (list_price?.alerts ?? []).filter((a) => a.type === type);
  const active = alerts.filter(pending);
  const summary = inboxSummary(alerts);
  const knownAmount = active.some((a) => a.impact.amount_cop != null);
  const amount = !active.length ? 0 : knownAmount ? belowCost ? summary.losses : summary.atRisk : null;
  return <main className="mx-auto max-w-[1500px] space-y-7 px-4 py-7 lg:px-8 xl:px-10">
    <header className="flex items-start gap-4"><span className={`grid size-12 shrink-0 place-items-center rounded-2xl color-${m.color}`}><Icon name={m.icon} size={25} /></span><div><p className="eyebrow">{m.label}</p><h1 className="mt-1 font-display text-3xl font-semibold tracking-[-0.04em]">{m.name}</h1><p className="mt-2 max-w-2xl text-[15px] text-ink-3">{belowCost ? "Cada venta con pérdida, visible. Consulta el informe y registra la revisión de gerencia." : "Identifica clientes que se alejan, revisa la evidencia y prepara una acción de retención."}</p></div></header>
    {!list_price ? <ErrorNotice>No se pudieron cargar los expedientes. Comprueba la conexión con la API.</ErrorNotice> : <>
      <Indicators items={[
        { name: belowCost ? "Informes por revisar" : "Clientes por atender", value: numberFormat(belowCost ? active.length : new Set(active.map((a) => a.entity.entity_id)).size), detail: "En el corte actual" },
        { name: belowCost ? "Pérdida facturada por revisar" : "Exposición estimada", value: currencyFormat(amount), detail: `${active.filter((a) => a.impact.amount_cop == null).length ? "Hay casos sin cuantificar · " : ""}COP${belowCost ? " · pérdida realizada" : " · no equivale a pérdida"}` },
        { name: "Prioridad alta", value: numberFormat(active.filter((a) => ["high", "critical"].includes(a.severity)).length), detail: "Alertas altas o críticas" },
        { name: belowCost ? "Informes revisados" : "Propuestas listas", value: numberFormat(belowCost ? alerts.filter((a) => a.episode_status === "closed").length : active.filter((a) => a.status === "proposal").length), detail: belowCost ? "Con acuse de revisión" : "Para decidir con evidencia" },
      ]} />
      <div className="flex items-start gap-3 rounded-xl border border-line bg-paper px-4 py-3 text-[13px] text-ink-2"><Icon name={belowCost ? "shield" : "chispa"} size={18} className="mt-0.5 text-accent" /><p>{belowCost ? "Abre un informe para revisar la pérdida, el contexto del vendedor y las medidas sugeridas. El acuse deja constancia en la bitácora." : "Cada expediente reúne el cambio de compra, la evidencia, las alternativas comerciales y el seguimiento del cliente."}</p></div>
      <AreaListing alerts={alerts} belowCost={belowCost} />
    </>}
  </main>;
}

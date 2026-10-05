"use client";

import { useDeferredValue, useState } from "react";
import { Icon } from "@/components/icon";
import { CaseCard } from "@/components/case-card";
import type { Alert } from "@/lib/api";
import { pending } from "@/lib/sections";

export function AreaListing({ alerts, belowCost = false }: { alerts: Alert[]; belowCost?: boolean }) {
  const [search, setSearch] = useState("");
  const filter = useDeferredValue(search.trim().toLocaleLowerCase("es"));
  const [status, setStatus] = useState("active");
  const [order, setOrder] = useState("urgency");
  const severity = ["critical", "high", "medium", "low"];
  const groups = { active: alerts.filter(pending), history: alerts.filter((a) => !pending(a)), all_items: alerts };
  const visible = groups[status as keyof typeof groups].filter((a) => `${a.title} ${a.entity.label} ${a.entity.entity_id} ${a.alert_id}`.toLocaleLowerCase("es").includes(filter)).sort((a, b) => order === "amount" ? (b.impact.amount_cop ?? -1) - (a.impact.amount_cop ?? -1) : order === "recent" ? b.simulated_date.localeCompare(a.simulated_date) : severity.indexOf(a.severity) - severity.indexOf(b.severity));
  return <section className="space-y-5" aria-label={belowCost ? "Informes de ventas bajo costo" : "Expedientes de fuga de clientes"}>
    <div className="surface flex flex-wrap items-center gap-3 p-3">
      <div className="flex rounded-lg bg-desk p-1" aria-label="Filtrar por estado">{(["active", "history", "all_items"] as const).map((s) => <button key={s} type="button" aria-pressed={status === s} onClick={() => setStatus(s)} className={`min-h-9 rounded-md px-3 text-[12px] ${status === s ? "bg-paper font-semibold shadow-sm" : "text-ink-3 hover:text-ink"}`}>{s === "active" ? belowCost ? "Por revisar" : "Activos" : s === "history" ? "Historial" : "Todos"}<span className="figure ml-2 text-ink-3">{groups[s].length}</span></button>)}</div>
      <label className="relative min-w-44 flex-1 sm:ml-auto sm:max-w-72"><span className="sr-only">Buscar expediente</span><Icon name="search" size={16} className="absolute top-3 left-3 text-ink-3" /><input type="search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder={belowCost ? "Buscar vendedor o informe…" : "Buscar cliente o expediente…"} className="h-10 w-full rounded-lg border border-line py-2 pr-3 pl-9 text-[13px]" /></label>
      <label><span className="sr-only">Ordenar expedientes</span><select value={order} onChange={(e) => setOrder(e.target.value)} className="h-10 rounded-lg border border-line bg-paper px-3 text-[13px]"><option value="urgency">Más urgentes</option><option value="recent">Más recientes</option><option value="amount">Mayor monto</option></select></label>
    </div>
    <p className="text-[13px] text-ink-3" role="status">{visible.length} {visible.length === 1 ? "expediente" : "expedientes"}{filter && ` para “${search.trim()}”`}</p>
    {visible.length ? <ul className="grid gap-4 md:grid-cols-2 2xl:grid-cols-3">{visible.map((a) => <CaseCard key={a.alert_id} alert={a} />)}</ul> : <div className="surface flex flex-col items-center px-6 py-14 text-center"><span className="grid size-14 place-items-center rounded-2xl bg-accent-soft text-accent"><Icon name={filter ? "search" : "check"} size={26} /></span><h2 className="mt-4 font-display text-lg font-semibold">{filter ? "No encontramos coincidencias" : "Sin expedientes en esta vista"}</h2><p className="mt-2 max-w-sm text-[14px] text-ink-3">{filter ? "Prueba con otro nombre o identificador." : "Cambia el filtro para consultar el historial. Los nuevos casos aparecerán en cuanto se detecten."}</p>{(filter || status !== "all_items") && <button type="button" onClick={() => { setSearch(""); setStatus("all_items"); }} className="mt-5 rounded-lg border border-line px-4 py-2 text-[13px] font-semibold hover:bg-desk">Mostrar todos</button>}</div>}
  </section>;
}

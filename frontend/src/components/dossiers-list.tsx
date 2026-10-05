"use client";

import { usePathname } from "next/navigation";
import { useState } from "react";

import { Severity } from "@/components/labels";
import { CaseCard } from "@/components/case-card";
import type { Alert } from "@/lib/api";
import { groupDigest } from "@/lib/digest";
import { TYPE_LABEL, currencyFormat, byDecide } from "@/lib/format";

const SEVERITY = ["low", "medium", "high", "critical"];

const ORDERS = {
  urgency: { name: "Más urgentes", compare: (a: Alert, b: Alert) =>
    SEVERITY.indexOf(b.severity) - SEVERITY.indexOf(a.severity) || (b.impact.amount_cop ?? 0) - (a.impact.amount_cop ?? 0) },
  amount: { name: "Mayor monto", compare: (a: Alert, b: Alert) => (b.impact.amount_cop ?? -1) - (a.impact.amount_cop ?? -1) },
  recent: { name: "Más recientes", compare: (a: Alert, b: Alert) => b.simulated_date.localeCompare(a.simulated_date) },
};
type Order = keyof typeof ORDERS;
type Tab = "pending_items" | "decided" | "routine";

export function DossiersList({ inbox, digest }: { inbox: Alert[]; digest: Alert[] }) {
  const route = usePathname();
  const open = (a: Alert) => route === `/bandeja/${a.alert_id}`;
  const closed = (a: Alert) => !byDecide(a.status) || a.closed_by_repurchase || a.episode_status === "closed";
  const price_lists: Record<Tab, Alert[]> = {
    pending_items: inbox.filter((a) => !closed(a)),
    decided: inbox.filter(closed),
    routine: digest,
  };
  const groups = groupDigest(digest);
  const [tab, setTab] = useState<Tab>(
    () => (Object.keys(price_lists) as Tab[]).find((p) => price_lists[p].some(open)) ?? "pending_items",
  );
  const [order, setOrder] = useState<Order>("urgency");
  const names: Record<Tab, string> = { pending_items: "Por decidir", decided: "Decididos", routine: "Rutinarios" };

  return (
    <div className="px-4 pt-5 pb-6 lg:px-5">
      <div role="tablist" aria-label="Expedientes" className="grid grid-cols-3 gap-1 rounded-doc bg-line-soft p-1">
        {(Object.keys(names) as Tab[]).map((p) => (
          <button
            key={p}
            type="button"
            role="tab"
            id={`pestana-${p}`}
            aria-selected={tab === p}
            aria-controls="lista-pestana"
            onClick={() => setTab(p)}
            className={`min-h-10 rounded-doc px-2 text-[14px] transition-colors duration-150 ease-[var(--ease-exit)] ${
              tab === p ? "bg-paper font-semibold text-ink shadow-[0_1px_2px_rgba(15,35,65,0.12)]" : "text-ink-2 hover:text-ink"
            }`}
          >
            {names[p]} <span className="figure text-ink-3">{p === "routine" ? groups.length : price_lists[p].length}</span>
          </button>
        ))}
      </div>

      <div id="lista-pestana" role="tabpanel" aria-labelledby={`pestana-${tab}`}>
        {tab !== "routine" && (
          <>
            <div className="mt-4 mb-3 flex items-center justify-between gap-3">
              <h2 className="text-[15px] font-semibold text-ink">{names[tab]}</h2>
              <label className="flex items-center gap-2 text-[14px] text-ink-2">
                <span className="sr-only">Ordenar por</span>
                <select
                  value={order}
                  onChange={(e) => setOrder(e.target.value as Order)}
                  className="min-h-10 rounded-doc border border-line bg-paper px-2 text-[14px] text-ink"
                >
                  {(Object.keys(ORDERS) as Order[]).map((o) => <option key={o} value={o}>{ORDERS[o].name}</option>)}
                </select>
              </label>
            </div>
            {price_lists[tab].length === 0 ? (
              <p className="rounded-doc border border-dashed border-line px-4 py-6 text-[15px] text-ink-2">
                {tab === "pending_items" ? "Nada por decidir hoy." : "Sin decisiones todavía."}
              </p>
            ) : (
              <ol className="space-y-2.5">
                {[...price_lists[tab]].sort(ORDERS[order].compare).map((a) => (
                  <CaseCard key={a.alert_id} alert={a} open={open(a)} />
                ))}
              </ol>
            )}
          </>
        )}

        {tab === "routine" && (
          <>
            <h2 className="mt-4 mb-3 text-[15px] font-semibold text-ink">{digest.length} avisos</h2>
            {groups.length === 0 ? (
              <p className="rounded-doc border border-dashed border-line px-4 py-6 text-[15px] text-ink-2">Sin avisos.</p>
            ) : (
              <ol className="space-y-2.5">
                {groups.map((g) => {
                  const types = [...new Set(g.alerts.map((a) => TYPE_LABEL[a.type] ?? a.type))];
                  return (
                    <li key={g.key}>
                      <details open={g.alerts.some(open)} className="group rounded-doc border border-line bg-paper">
                        <summary className="block cursor-pointer list-none p-4">
                          <span className="flex items-center gap-2">
                            <Severity level={g.worst} />
                            <span className="text-[13px] text-ink-3">{g.entityId}</span>
                            <span className="ml-auto text-[13px] text-ink-2">
                              {g.alerts.length} {g.alerts.length === 1 ? "aviso" : "avisos"}
                              <svg aria-hidden width="14" height="14" viewBox="0 0 20 20" className="ml-1 inline transition-transform duration-150 group-open:rotate-180">
                                <path d="m5 8 5 5 5-5" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
                              </svg>
                            </span>
                          </span>
                          <span className="mt-2 block text-[15px] font-semibold text-ink">{types.join(" · ")}</span>
                          {g.overdue !== null && (
                            <span className="mt-1 flex items-baseline gap-2">
                              <span className="figure font-display text-[17px] font-semibold text-ink">{currencyFormat(g.overdue)}</span>
                              <span className="text-[13px] text-ink-3">vencidos en el último aviso{g.overCreditLimit && " · sobre cupo"}</span>
                            </span>
                          )}
                        </summary>
                        <ol className="space-y-2 border-t border-line-soft bg-desk/60 p-2">
                          {g.alerts.map((a) => <CaseCard key={a.alert_id} alert={a} open={open(a)} />)}
                        </ol>
                      </details>
                    </li>
                  );
                })}
              </ol>
            )}
          </>
        )}
      </div>
    </div>
  );
}

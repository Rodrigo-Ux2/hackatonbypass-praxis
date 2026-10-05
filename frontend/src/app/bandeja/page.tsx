import Link from "next/link";

import { Severity } from "@/components/labels";
import { TypeIcon } from "@/components/icons";
import { api, type SimulationStatus, type AlertsList } from "@/lib/api";
import { groupDigest, inboxSummary } from "@/lib/digest";
import { count, IMPACT_LABEL, TYPE_LABEL, receivablesIs, longDateFormat, currencyFormat, byDecide } from "@/lib/format";

/** Summary of the day: the money at stake and the three highest-value decisions, in business language. */
export default async function DaySummary() {
  const [list_price, digest, simulation] = await Promise.all([
    api<AlertsList>("/alerts?inbox=inbox"),
    api<AlertsList>("/alerts?inbox=digest"),
    api<SimulationStatus>("/simulation"),
  ]);
  const { pending_items, atRisk, losses } = inboxSummary(list_price.alerts);
  const routine = groupDigest(digest.alerts.filter((a) => byDecide(a.status) && !receivablesIs(a)));
  const routineOverdue = routine.reduce((total, g) => total + (g.overdue ?? 0), 0);
  // Routine receivables only live in their own tab: here is the notice, with the overdue amount counted once per customer.
  const routineReceivables = groupDigest(digest.alerts.filter((a) => byDecide(a.status) && receivablesIs(a)));
  const receivablesOverdue = routineReceivables.reduce((total, g) => total + (g.overdue ?? 0), 0);
  const keys = [...pending_items].sort((a, b) => (b.impact.amount_cop ?? 0) - (a.impact.amount_cop ?? 0)).slice(0, 3);

  return (
    <article className="rounded-doc border border-line bg-paper">
      <header className="border-b border-line-soft px-5 py-6 sm:px-8 sm:py-8">
        <p className="text-[14px] text-ink-2">Resumen del {longDateFormat(simulation.simulated_date)}</p>
        <h1 className="mt-2 max-w-[24ch] font-display text-[30px] leading-[1.15] font-semibold tracking-[-0.02em] text-balance sm:text-[40px]">
          {pending_items.length === 0
            ? "No hay expedientes esperando decisión."
            : `${pending_items.length} ${pending_items.length === 1 ? "expediente espera" : "expedientes esperan"} su revisión`}
        </h1>
        {atRisk > 0 && (
          <p className="mt-4 inline-flex items-center rounded-doc bg-amber px-3 py-2 font-display text-[18px] font-semibold text-dark">
            <span className="figure">{currencyFormat(atRisk)}</span>&nbsp;en juego
          </p>
        )}
        {losses > 0 && (
          <p className="mt-3 text-[16px] text-rejection">
            <span className="figure font-semibold">{currencyFormat(losses)}</span> en ventas bajo costo por revisar
          </p>
        )}
      </header>

      {keys.length > 0 && (
        <section aria-labelledby="keys" className="px-5 py-6 sm:px-8">
          <h2 id="keys" className="text-[16px] font-semibold text-ink">Mayor valor</h2>
          <ol className="mt-4 space-y-2.5">
            {keys.map((a) => (
              <li key={a.alert_id}>
                <Link
                  href={`/bandeja/${a.alert_id}`}
                  className="group grid grid-cols-[auto_minmax(0,1fr)] items-start gap-x-3 gap-y-2 rounded-doc border border-line p-4 no-underline transition-[border-color] duration-150 ease-[var(--ease-exit)] hover:border-ink-3 sm:grid-cols-[auto_minmax(0,1fr)_auto]"
                >
                  <TypeIcon type={a.type} className="mt-0.5 text-ink-2" />
                  <span>
                    <span className="block text-[15px] font-semibold text-ink">{TYPE_LABEL[a.type] ?? a.type} · {a.entity.label}</span>
                    <span className="mt-1 block text-[15px] leading-snug text-ink-2">{a.title}</span>
                  </span>
                  <span className="col-start-2 flex items-center gap-3 sm:col-start-3 sm:row-start-1 sm:flex-col sm:items-end sm:gap-1">
                    <span className="figure font-display text-[18px] font-semibold text-ink">{currencyFormat(a.impact.amount_cop)}</span>
                    <span className="text-[13px] text-ink-3">{a.impact.amount_cop != null && IMPACT_LABEL[a.impact.impact_type]}</span>
                    <Severity level={a.severity} />
                  </span>
                </Link>
              </li>
            ))}
          </ol>
        </section>
      )}

      {(routineReceivables.length > 0 || routine.length > 0) && (
        <section aria-labelledby="also" className="border-t border-line-soft px-5 py-6 sm:px-8">
          <h2 id="also" className="text-[16px] font-semibold text-ink">Rutinario, sin decisión inmediata</h2>
          <div className="mt-3 grid gap-2.5 sm:grid-cols-2">
            {routineReceivables.length > 0 && (
              <Link href="/cartera" className="rounded-doc border border-line p-4 no-underline transition-[border-color] duration-150 ease-[var(--ease-exit)] hover:border-ink-3">
                <p className="text-[14px] text-ink-2">Cartera · {count(routineReceivables.length, "cliente")}</p>
                <p className="figure mt-1 font-display text-[20px] font-semibold text-ink">{currencyFormat(receivablesOverdue)}</p>
              </Link>
            )}
            {routine.length > 0 && (
              <div className="rounded-doc border border-line p-4">
                <p className="text-[14px] text-ink-2">Otros incumplimientos · {count(routine.length, "cliente")}</p>
                <p className="figure mt-1 font-display text-[20px] font-semibold text-ink">{routineOverdue > 0 ? currencyFormat(routineOverdue) : "—"}</p>
              </div>
            )}
          </div>
        </section>
      )}

    </article>
  );
}

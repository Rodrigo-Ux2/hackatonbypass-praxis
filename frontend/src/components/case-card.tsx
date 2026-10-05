import Link from "next/link";

import { Status, Severity } from "@/components/labels";
import { TypeIcon } from "@/components/icons";
import type { Alert } from "@/lib/api";
import { IMPACT_LABEL, TYPE_LABEL, shortDateFormat, currencyFormat } from "@/lib/format";

/** Card for a case: severity, type, entity, headline and money at stake. */
export function CaseCard({ alert, open = false }: { alert: Alert; open?: boolean }) {
  return (
    <li>
      <Link
        href={`/bandeja/${alert.alert_id}`}
        aria-current={open ? "page" : undefined}
        className={`group block h-full rounded-doc border bg-paper p-4 no-underline transition-[border-color,box-shadow] duration-150 ease-[var(--ease-exit)] ${
          open
            ? "border-primary ring-1 ring-primary shadow-sm"
            : "border-line hover:border-ink-3"
        }`}
      >
        <span className="flex flex-wrap items-center gap-2">
          <Severity level={alert.severity} />
          <span className="text-[13px] text-ink-3">{alert.alert_id}</span>
          <span className="ml-auto text-[13px] text-ink-3">{shortDateFormat(alert.simulated_date)}</span>
        </span>
        <span className="mt-3 flex gap-2.5">
          <TypeIcon type={alert.type} className="mt-0.5 text-ink-2" />
          <span className="min-w-0">
            <span className="block text-[15px] leading-snug font-semibold text-ink">
              {TYPE_LABEL[alert.type] ?? alert.type} · {alert.entity.label}
            </span>
            <span className="mt-1 line-clamp-2 block text-[14px] leading-snug text-ink-2">{alert.title}</span>
          </span>
        </span>
        <span className="mt-4 flex flex-wrap items-baseline gap-x-2 gap-y-1 border-t border-line-soft pt-3">
          <span className={`figure font-display text-[18px] font-semibold tracking-[-0.01em] ${alert.impact.amount_cop == null ? "text-ink-3" : "text-ink"}`}>
            {currencyFormat(alert.impact.amount_cop)}
          </span>
          {alert.impact.amount_cop != null && (
            <span className="text-[13px] text-ink-3">{IMPACT_LABEL[alert.impact.impact_type]}</span>
          )}
          <span className="ml-auto text-[13px]">
            {alert.type === "sale_below_cost"
              ? <span className="text-ink-2">{alert.episode_status === "closed" ? "Revisada" : "Por revisar"}</span>
              : <Status status={alert.status} />}
          </span>
        </span>
      </Link>
    </li>
  );
}

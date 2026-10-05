import type { Alert } from "@/lib/api";
import { receivablesIs, byDecide } from "@/lib/format";

const SEVERITY = ["low", "medium", "high", "critical"];

export type DigestGroup = {
  key: string;
  entityId: string;
  alerts: Alert[];
  worst: string;
  /** Overdue balance according to the most recent receivables notice; null if the group is not receivables. */
  overdue: number | null;
  overCreditLimit: boolean;
};

const mostSevere = (a: Alert, b: Alert) =>
  SEVERITY.indexOf(b.severity) - SEVERITY.indexOf(a.severity) || b.simulated_date.localeCompare(a.simulated_date);

/** Digest per entity: the worst case first and a single figure per customer, without adding up each bucket's notices. */
export function groupDigest(alerts: Alert[]): DigestGroup[] {
  const byEntity = new Map<string, Alert[]>();
  for (const alert of alerts) {
    const key = `${alert.entity.entity_type}:${alert.entity.entity_id}`;
    byEntity.set(key, [...(byEntity.get(key) ?? []), alert]);
  }
  const groups = [...byEntity].map(([key, group]) => {
    const sorted = [...group].sort(mostSevere);
    const lastOverdue = group
      .filter((a) => a.type === "overdue_receivables")
      .sort((a, b) => b.simulated_date.localeCompare(a.simulated_date))[0];
    return {
      key,
      entityId: group[0].entity.entity_id,
      alerts: sorted,
      worst: sorted[0].severity,
      overdue: lastOverdue?.impact.amount_cop ?? null,
      overCreditLimit: group.some((a) => a.type === "over_credit_limit"),
    };
  });
  return groups.sort(
    (a, b) => SEVERITY.indexOf(b.worst) - SEVERITY.indexOf(a.worst) || (b.overdue ?? 0) - (a.overdue ?? 0),
  );
}

const pending = (a: Alert) => byDecide(a.status) && !a.closed_by_repurchase && a.episode_status !== "closed";

/** Money at stake of pending alerts: each exposure only once, with the alert type that contributes it.
 * Losses already invoiced are left out: they are not exposure. */
export function exposures(alerts: Alert[]): Map<string, { amount: number; type: string }> {
  const result = new Map<string, { amount: number; type: string }>();
  alerts.filter(pending).filter((a) => a.impact.impact_type !== "realized_loss").forEach((a) => {
    // Receivables alerts carry no exposure_id: a customer's overdue amount is counted only once.
    const key = a.impact.exposure_id ?? (receivablesIs(a) ? `cartera:${a.entity.entity_id}` : a.alert_id);
    const amount = a.impact.amount_cop ?? 0;
    if (amount >= (result.get(key)?.amount ?? 0)) result.set(key, { amount, type: a.type });
  });
  return result;
}

/** Inbox figures: what is pending and the money committed, counting each exposure only once. */
export function inboxSummary(inbox: Alert[]) {
  const pending_items = inbox.filter(pending);
  return {
    pending_items,
    critical: pending_items.filter((a) => a.severity === "high" || a.severity === "critical").length,
    atRisk: [...exposures(inbox).values()].reduce((total, e) => total + e.amount, 0),
    losses: pending_items.filter((a) => a.impact.impact_type === "realized_loss")
      .reduce((total, a) => total + (a.impact.amount_cop ?? 0), 0),
    inFollowUp: inbox.filter((a) => a.status === "executed").length,
    approved: inbox.filter((a) => a.statuses_history.some((c) => c.status === "approved")).length,
  };
}

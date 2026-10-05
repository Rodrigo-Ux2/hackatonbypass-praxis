"""Draft (sandbox) effects of an approved alternative and result verification.

The platform Executor writes these rows into its sandbox tables after passing guardrails; nothing touches the
dataset tables. The idempotency key is alert + action (plan, section 7 step 8).
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from contracts.alert import Alert, AlertType
from contracts.package import Alternative
from prices import detectors
from prices.actions import CATALOG
from prices.queries import Record


def effects(alert: Alert, alternative: Alternative) -> list[dict[str, Any]]:
    action = CATALOG[alternative.action_id]
    key = f"{alert.alert_id}:{alternative.action_id}"
    since = (alert.simulated_date + timedelta(days=1)).isoformat()
    p = alternative.parameters
    rows: list[dict[str, Any]] = []
    if action.tool in ("draft_list_price", "draft_max_discount"):
        for x in p.get("prices", []):
            if action.tool == "draft_list_price" and x["new_price"] != x["current_price"]:
                rows.append({"table": "draft_list_price", "row": {
                    "sku": x["sku"], "current_price": x["current_price"], "new_price": x["new_price"],
                    "valid_from": since}})
            for seg, d in x.get("max_discount_pct", {}).items():
                rows.append({"table": "draft_max_discount", "row": {
                    "sku": x["sku"], "segment": seg, "max_discount_pct": d, "floor_net_price": x["floor_net_price"],
                    "valid_from": since}})
    elif action.tool == "salesperson_review":
        rows.append({"table": "salesperson_review", "row": {"salesperson_id": p["salesperson_id"], "since": since,
                                                             "reviews": action.owner}})
    elif action.tool == "quoter_rule":
        rows.append({"table": "quoter_rule", "row": {"salesperson_id": p["salesperson_id"], "caps_pct": p["caps_pct"],
                                                           "since": since}})
    else:
        rows.append({"table": "task", "row": {"owner": action.owner, "description": alternative.description,
                                                 "parameters": p}})
    for f in rows:
        f.update({"alert_id": alert.alert_id, "action_id": alternative.action_id, "idempotency_key": key})
    return rows


def active_follows(reg: Record, alert: Alert, cutoff: date) -> bool:
    """Result verification when the clock advances: does the detector still see the same cause?

    With the kit data the price does not change even if the draft is approved, so a price alert
    will remain active; the platform must combine this with what the sandbox says was executed."""
    detector = {
        AlertType.cost_rise_without_adjustment: detectors.supplier_cost_rise,
        AlertType.discount_outside_policy: detectors.salesperson_discounts,
        AlertType.price_outside_list: detectors.price_vs_list,
    }.get(alert.type)
    if detector is None:
        return False
    return any(a.cause_key == alert.cause_key for a in detector(reg, cutoff))


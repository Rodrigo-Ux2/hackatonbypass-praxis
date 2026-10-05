"""Deterministic detectors of the prices and discounts domain (Lookout, plan section 8).

They produce the Alert contract. Titles, amounts and metrics come from recorded queries; no figure
is written by a model. Detections with the same cause are merged by `cause_key`.

| Detector                  | Type                     | Rule                                                    | Cause key           |
|---------------------------|--------------------------|---------------------------------------------------------|---------------------|
| supplier_cost_rise        | cost_rise_without_adjustment | cost +5% over that of the current price (OPE-POL-007 §4) | supplier:<id>       |
| salesperson_discounts     | discount_outside_policy  | discount > cap without approval (COM-POL-002 §2, §5)    | salesperson:<id>    |
| price_vs_list             | price_outside_list       | unit price different from the list                      | sku:<id>:price      |
| sale_below_cost           | sale_below_cost          | net value < cost (COM-POL-002 §4)                       | depends on the cause |
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

import numpy as np

from adapters.ids import legacy_key
from contracts.alert import (Alert, Inbox, StatusChange, Confidence, Detector, Entity, AlertStatus, Impact,
                              Metric, ConfidenceLevel, PolicyRef, Severity, AlertType, EntityType, ImpactType)
from prices import config
from prices.queries import ALL, Record

SEVERITY_ORDER = [Severity.critical, Severity.high, Severity.medium, Severity.low]


def f(x: float, dec: int = 1) -> str:
    """Number in Colombian format for titles: 21,4 · 1.234.567."""
    if float(x).is_integer() and dec == 0 or abs(x) >= 1000:
        return f"{round(x):,}".replace(",", ".")
    return f"{round(x, dec):g}".replace(".", ",")


def business_days(since: str | date, until: date) -> int:
    return int(np.busday_count(date.fromisoformat(str(since)), until + timedelta(days=1)))


def _alert(type, entity, key, title, severity, impact, confidence, metrics, evidence, policies, detector,
            cutoff, grouped=1) -> Alert:
    now = datetime.now(timezone.utc)
    return Alert(
        alert_id="AP-" + hashlib.sha1(legacy_key(f"{type}|{key}").encode()).hexdigest()[:6].upper(),
        type=type, entity=entity, cause_key=key, grouped_alerts=grouped, title=title,
        severity=severity, inbox=Inbox.inbox if severity in (Severity.critical, Severity.high) else Inbox.digest,
        impact=impact, confidence=confidence, metrics=metrics, evidence_refs=list(dict.fromkeys(evidence)),
        policy_refs=[PolicyRef(code=c, section=s) for c, s in policies],
        detector=Detector(detector_id=detector, detector_version=config.DETECTOR_VERSION),
        simulated_date=cutoff, status=AlertStatus.new,
        statuses_history=[StatusChange(status=AlertStatus.new, actor="lookout", at=now)], created_at=now)


# ----------------------------------------------------------------------------------------
# 1 · Supplier cost rise without price adjustment (trigger 1)
# ----------------------------------------------------------------------------------------
def supplier_cost_rise(reg: Record, cutoff: date) -> list[Alert]:
    all_items = reg.execute("cost_rise_without_adjustment", cutoff, threshold=config.COST_RISE_THRESHOLD, supplier_id=ALL).rows
    by_prov: dict[str, list[dict]] = defaultdict(list)
    for r in all_items:
        by_prov[r["supplier_id"]].append(r)
    alerts = []
    for pid, _ in sorted(by_prov.items()):
        q_rise = reg.execute("cost_rise_without_adjustment", cutoff, threshold=config.COST_RISE_THRESHOLD, supplier_id=pid)
        q_marg = reg.execute("margin_before_and_after_rise", cutoff, threshold=config.COST_RISE_THRESHOLD, supplier_id=pid)
        skus = q_rise.rows
        marg = {m["sku"]: m for m in q_marg.rows}
        q_hist = reg.execute("supplier_costs_history", cutoff, skus=",".join(s["sku"] for s in skus))
        for s in skus:
            m = marg.get(s["sku"], {})
            s["margin_from_rise_pct"] = m.get("margin_from_rise_pct")
            s["margin_before_pct"] = m.get("margin_before_pct")
            s["lost_margin_cop"] = m.get("lost_margin_cop") or 0
            s["business_days"] = business_days(s["rise_date"], cutoff)
        below_cost = [s for s in skus if (s["margin_from_rise_pct"] or 0) < 0]
        below_min = [s for s in skus if s["margin_from_rise_pct"] is not None
                    and s["margin_from_rise_pct"] < s["min_margin_pct"]]
        jump = any(s["max_jump_pct"] > 100 * config.COST_RISE_THRESHOLD for s in skus)
        # A cost jump in a single validity is the strong signal; the accumulated monthly drift also
        # breaches OPE-POL-007 §4 but goes to the Digest unless it already leaves sales below cost (precision).
        if jump and (below_cost or below_min):
            sev = Severity.critical
        elif jump or below_cost:
            sev = Severity.high
        else:
            sev = Severity.medium
        worst = min(skus, key=lambda s: s["margin_from_rise_pct"] if s["margin_from_rise_pct"] is not None else 99)
        q_line = reg.execute("line_weekly_margin", cutoff, line=worst["line"])
        lines = sorted({s["line"] for s in skus})
        max_rise = max(s["rise_pct"] for s in skus)
        lost = sum(s["lost_margin_cop"] for s in skus)
        title = (f"{pid} subió el costo de {len(skus)} SKU (hasta {f(max_rise)}%) y el precio de lista no se ha revisado"
                  + (f"; {below_cost[0]['sku']} ya se vende bajo el costo" if below_cost else ""))
        metrics = [
            Metric(name="max_cost_rise_pct", value=max_rise, unit="%", threshold="> 5% sin revisión de precio",
                    query_id=q_rise.query.query_id),
            Metric(name="business_days_without_review", value=max(s["business_days"] for s in skus), baseline=10,
                    unit="días hábiles", threshold="revisar en máximo 10 días hábiles", query_id=q_rise.query.query_id),
        ]
        if worst["margin_from_rise_pct"] is not None:
            metrics.append(Metric(name=f"margen_desde_alza_{worst['sku']}", value=worst["margin_from_rise_pct"],
                                    baseline=worst["margin_before_pct"], unit="%",
                                    threshold=f"mínimo de la línea {f(worst['min_margin_pct'])}%",
                                    query_id=q_marg.query.query_id))
        policies = [("OPE-POL-007", "4")] + ([("COM-POL-002", "4")] if below_cost else [])
        alerts.append(_alert(
            AlertType.cost_rise_without_adjustment,
            Entity(entity_type=EntityType.supplier, entity_id=pid,
                    label=f"Proveedor {pid} · {len(skus)} SKU de {', '.join(lines)}"),
            f"supplier:{pid}", title, sev,
            Impact(amount_cop=max(int(lost), 0), impact_type=ImpactType.recoverable,
                    formula_id="lost_margin_by_rise", query_ids=[q_marg.query.query_id]),
            Confidence(value=0.9 if jump else 0.7, level=ConfidenceLevel.high if jump else ConfidenceLevel.medium,
                      reason="Alza registrada en una sola vigencia y precio de lista sin cambio" if jump
                      else "Alza acumulada en varias vigencias; la política igual pide revisar el precio"),
            metrics, [q_rise.query.query_id, q_marg.query.query_id, q_hist.query.query_id,
                       q_line.query.query_id], policies, "supplier_cost_rise", cutoff, grouped=len(skus)))
    return alerts


# ----------------------------------------------------------------------------------------
# 2 · Out-of-policy discounts per salesperson (COM-POL-002 §2, §3 and §5)
# ----------------------------------------------------------------------------------------
def _streak(weeks: list[str], cutoff: date) -> int:
    """Consecutive weeks with out-of-policy lines that end in the cutoff week or the previous one."""
    start = cutoff - timedelta(days=cutoff.weekday())
    marked = set(weeks)
    current = start if start.isoformat() in marked else start - timedelta(days=7)
    n = 0
    while current.isoformat() in marked:
        n += 1
        current -= timedelta(days=7)
    return n


def salesperson_discounts(reg: Record, cutoff: date) -> list[Alert]:
    all_items = reg.execute("discounts_outside_week_policy", cutoff, salesperson_id=ALL).rows
    by_salesperson: dict[str, list[dict]] = defaultdict(list)
    for r in all_items:
        by_salesperson[r["salesperson_id"]].append(r)
    alerts = []
    for vid, rows in sorted(by_salesperson.items()):
        streak = _streak([r["week"] for r in rows], cutoff)
        recent = [r for r in rows if date.fromisoformat(r["week"]) >= cutoff - timedelta(days=35)]
        if not recent:
            continue  # old and isolated breaches: they do not generate a new alert
        q_week = reg.execute("discounts_outside_week_policy", cutoff, salesperson_id=vid)
        q_salesperson = reg.execute("salesperson", cutoff, salesperson_id=vid)
        since = min(r["week"] for r in (q_week.rows[-streak:] if streak else recent))
        q_imp = reg.execute("salesperson_margin_with_caps", cutoff, salesperson_id=vid, since=date.fromisoformat(since))
        period = [r for r in q_week.rows if r["week"] >= since]
        lines = sum(r["lines"] for r in period)
        excess = sum(r["excess_discount_cop"] for r in period)
        sev = Severity.critical if streak >= config.PENALTY_CONSECUTIVE_WEEKS else Severity.high
        region = q_salesperson.rows[0]["region"] if q_salesperson.rows else ""
        title = (f"El vendedor {vid} dio {lines} descuentos sobre el tope sin aprobación"
                  + (f" en {streak} semanas seguidas" if streak >= 2 else " en las últimas semanas"))
        imp = q_imp.rows[0]
        alerts.append(_alert(
            AlertType.discount_outside_policy,
            Entity(entity_type=EntityType.salesperson, entity_id=vid, label=f"Vendedor {vid} · {region}"),
            f"salesperson:{vid}", title, sev,
            Impact(amount_cop=int(excess), impact_type=ImpactType.recoverable, formula_id="excess_discount",
                    query_ids=[q_week.query.query_id]),
            Confidence(value=0.95, level=ConfidenceLevel.high, reason="Incumplimiento directo de la política"),
            [Metric(name="consecutive_weeks", value=streak, baseline=config.PENALTY_CONSECUTIVE_WEEKS,
                     unit="weeks", threshold="2 semanas seguidas: pierde la facultad de cotizar sin revisión",
                     query_id=q_week.query.query_id),
             Metric(name="lines_outside_policy", value=lines, unit="líneas", threshold="cualquier línea",
                     query_id=q_week.query.query_id),
             Metric(name="margin_pct", value=imp["margin_pct"], baseline=imp["margin_with_cap_pct"], unit="%",
                     threshold="margen si respetara los topes", query_id=q_imp.query.query_id)],
            [q_week.query.query_id, q_imp.query.query_id, q_salesperson.query.query_id],
            [("COM-POL-002", "2"), ("COM-POL-002", "3"), ("COM-POL-002", "5")], "salesperson_discounts", cutoff,
            grouped=len(period)))
    return alerts


# ----------------------------------------------------------------------------------------
# 3 · Price different from the list (hidden-scenario candidate)
# ----------------------------------------------------------------------------------------
def price_vs_list(reg: Record, cutoff: date) -> list[Alert]:
    all_items = reg.execute("price_vs_list", cutoff, days=config.PRICE_WINDOW_DAYS, sku=ALL).rows
    alerts = []
    for r in all_items:
        q = reg.execute("price_vs_list", cutoff, days=config.PRICE_WINDOW_DAYS, sku=r["sku"])
        q_lp = reg.execute("sku_prices_list", cutoff, sku=r["sku"])
        h = q.rows[0]
        low = h["pct_vs_list"] < 0
        sev = Severity.critical if h["lines_below_cost"] else Severity.high
        title = (f"{h['name']} se vendió {f(abs(h['pct_vs_list']))}% {'bajo' if low else 'sobre'} el precio de lista "
                  f"en {h['lines']} líneas" + (f"; {h['lines_below_cost']} quedaron bajo el costo" if h["lines_below_cost"] else ""))
        alerts.append(_alert(
            AlertType.price_outside_list,
            Entity(entity_type=EntityType.sku, entity_id=h["sku"], label=h["name"]),
            f"sku:{h['sku']}:price", title, sev,
            Impact(amount_cop=max(int(h["difference_cop"]), 0), impact_type=ImpactType.recoverable,
                    formula_id="difference_vs_list", query_ids=[q.query.query_id]),
            Confidence(value=0.8, level=ConfidenceLevel.medium,
                      reason="La lista de precios no cambió; falta confirmar si hubo una promoción autorizada"),
            [Metric(name="pct_vs_list", value=h["pct_vs_list"], baseline=0, unit="%",
                     threshold="precio unitario distinto al de lista", query_id=q.query.query_id),
             Metric(name="lines_below_cost", value=h["lines_below_cost"], baseline=0, unit="líneas",
                     threshold="ninguna venta bajo costo sin aprobación escrita", query_id=q.query.query_id)],
            [q.query.query_id, q_lp.query.query_id], [("COM-POL-002", "4"), ("OPE-POL-007", "4")],
            "price_vs_list", cutoff, grouped=h["lines"]))
    return alerts


# ----------------------------------------------------------------------------------------
# 4 · Below-cost sale: attributed to its cause and merged with the alert of that cause
# ----------------------------------------------------------------------------------------
def sale_below_cost(reg: Record, cutoff: date, suppliers_with_rise: set[str]) -> list[Alert]:
    q = reg.execute("sale_below_cost", cutoff, days=config.PRICE_WINDOW_DAYS)
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in q.rows:
        if r["cause"] == "price_different_from_list":
            key = f"sku:{r['sku']}:price"
        elif r["cause"] == "discount_over_cap":
            key = f"salesperson:{r['salesperson_id']}"
        elif r["supplier_id"] in suppliers_with_rise:
            key = f"supplier:{r['supplier_id']}"
        else:
            key = f"sku:{r['sku']}:cost"
        groups[key].append(r)
    alerts = []
    for key, rows in groups.items():
        loss = sum(r["loss_cop"] for r in rows)
        lines = sum(r["lines"] for r in rows)
        type_ent, ent_id = (EntityType.sku, rows[0]["sku"]) if key.startswith("sku:") else \
            (EntityType.salesperson if key.startswith("salesperson:") else EntityType.supplier, key.split(":")[1])
        alerts.append(_alert(
            AlertType.sale_below_cost, Entity(entity_type=type_ent, entity_id=ent_id, label=ent_id), key,
            f"{lines} líneas se vendieron bajo el costo ({ent_id}); pérdida de ${f(loss, 0)}",
            Severity.medium, Impact(amount_cop=int(loss), impact_type=ImpactType.recoverable,
                                     formula_id="loss_below_cost", query_ids=[q.query.query_id]),
            Confidence(value=0.9, level=ConfidenceLevel.high, reason="Valor neto menor al costo registrado"),
            [Metric(name="lines_below_cost", value=lines, baseline=0, unit="líneas",
                     threshold="ninguna sin aprobación escrita de Gerencia General", query_id=q.query.query_id)],
            [q.query.query_id], [("COM-POL-002", "4")], "sale_below_cost", cutoff, grouped=lines))
    return alerts


def merge(alerts: list[Alert]) -> list[Alert]:
    """One cause, one alert: the main detection absorbs evidence and count of the others."""
    priority = {AlertType.sale_below_cost: 1}
    by_key: dict[str, Alert] = {}
    for a in sorted(alerts, key=lambda a: priority.get(a.type, 0)):
        if a.cause_key not in by_key:
            by_key[a.cause_key] = a
            continue
        p = by_key[a.cause_key]
        p.grouped_alerts += a.grouped_alerts
        p.evidence_refs = list(dict.fromkeys(p.evidence_refs + a.evidence_refs))
        refs = {(r.code, r.section) for r in p.policy_refs}
        p.policy_refs += [r for r in a.policy_refs if (r.code, r.section) not in refs]
        if SEVERITY_ORDER.index(a.severity) < SEVERITY_ORDER.index(p.severity):
            p.severity = a.severity
        if a.inbox == Inbox.inbox:
            p.inbox = Inbox.inbox
    return sorted(by_key.values(), key=lambda a: (SEVERITY_ORDER.index(a.severity), -a.impact.amount_cop))


def detect(reg: Record, cutoff: date) -> list[Alert]:
    """Runs the domain detectors on the simulated day `cutoff` and returns alerts merged by cause."""
    rises = supplier_cost_rise(reg, cutoff)
    other = salesperson_discounts(reg, cutoff) + price_vs_list(reg, cutoff)
    below_cost = sale_below_cost(reg, cutoff, {a.entity.entity_id for a in rises})
    return merge(rises + other + below_cost)

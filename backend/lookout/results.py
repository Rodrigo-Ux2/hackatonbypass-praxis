"""Outcome Monitor: as the clock advances it reviews each executed alert at 7, 30 and 60 simulated days after the execution.

Receivables: the alert is resolved if the customer paid at least 90% of what was overdue on the day of execution AND
the problem that triggered it is gone (trend, bucket of more than 15 days, over credit limit or concentration, depending on the type).
Paying the old while still falling behind on the new is not resolving. At 60 days, without meeting that, it ends up
unresolved. Each review leaves a result label (paid or did not pay) for learning.

Churn: same criterion on the snapshot at the horizon's cutoff. It is resolved if the customer bought again AND the detector
that opened the alert no longer fires; an isolated order that does not break the signal does not resolve. A repurchase does not prove that the
action caused it.
"""

from collections.abc import Callable
from datetime import date as Date, timedelta
from typing import Any

import psycopg

from agents.actions import rows
from agents.queries import execute
from contracts.alert import Alert, Metric, AlertType
from contracts.api import FollowUpResult, ResultVerification
from contracts.query import RecordedQuery
from data.churn import signals
from data.customers import decimal, evidence, date
from lookout.receivables import RECEIVABLES_STATUS, RECEIVABLES_TYPES, THRESHOLDS as RECEIVABLES_THRESHOLDS
from lookout.arrears import detection_query, number, format_cop

HORIZONS = (7, 30, 60)
RECOVERED_THRESHOLD_PCT = 90

Review = tuple[ResultVerification, list[RecordedQuery]]

# ponytail: an invoice counts as paid with any payment; the kit has no partial payments.
ARREARS_POLICY_RETRIEVAL = """
WITH pagadas_al_ejecutar AS (
  SELECT DISTINCT factura_id FROM centinela.v_pagos WHERE fecha_pago <= %(ejecucion)s),
objetivo AS (
  SELECT factura_id, valor_total FROM centinela.v_facturas
  WHERE cliente_id = %(cliente_id)s AND fecha_vencimiento < %(ejecucion)s
    AND factura_id NOT IN (SELECT factura_id FROM pagadas_al_ejecutar)),
pagadas AS (SELECT DISTINCT factura_id FROM centinela.v_pagos WHERE fecha_pago <= %(corte)s)
SELECT count(*) AS facturas_vencidas_al_ejecutar,
       count(p.factura_id) AS facturas_pagadas,
       round(coalesce(sum(o.valor_total), 0))::bigint AS monto_vencido_al_ejecutar_cop,
       round(coalesce(sum(o.valor_total) FILTER (WHERE p.factura_id IS NOT NULL), 0))::bigint AS monto_recuperado_cop,
       CASE WHEN coalesce(sum(o.valor_total), 0) = 0 THEN 100
            ELSE round(100 * coalesce(sum(o.valor_total) FILTER (WHERE p.factura_id IS NOT NULL), 0)
                       / sum(o.valor_total), 1) END AS pct_recuperado
FROM objetivo o LEFT JOIN pagadas p USING (factura_id)
"""


Problem = tuple[bool, str, list[Metric], RecordedQuery]


def _trend(connection: psycopg.Connection, customer_id: str, cutoff: Date) -> Problem:
    detection = detection_query(connection, customer_id, cutoff)
    d = (rows(detection) or [{}])[0]  # no row: there are no recent invoices to compare, the detector does not fire
    if not d:
        return False, "el retraso ya no supera el umbral frente a su histórico", [], detection
    active = bool(d["exceeds_threshold"])
    text = (f"sigue pagando en {number(d['median_recent_payment_days'])} días frente a "
             f"{number(d['median_historical_payment_days'])} de su histórico" if active
             else "el retraso ya no supera el umbral frente a su histórico")
    return active, text, [Metric(name="median_payment_days", value=d["median_recent_payment_days"],
                                   baseline=d["median_historical_payment_days"], unit="días",
                                   threshold="aumento > 50% vs. histórico", query_id=detection.query_id)], detection


def _receivables_status(connection: psycopg.Connection, type: AlertType, customer_id: str, cutoff: Date) -> Problem:
    status = execute(connection, "receivables_status", RECEIVABLES_STATUS, {"cutoff": cutoff, "customer_id": customer_id})
    e = (rows(status) or [{}])[0]  # no row: it has no open invoices
    q = status.query_id
    if type == AlertType.over_credit_limit:
        active = bool(e) and e["open_balance_cop"] > e["credit_limit_cop"]
        text = (f"su saldo de {format_cop(e['open_balance_cop'])} sigue sobre el cupo de {format_cop(e['credit_limit_cop'])}"
                 if active else "su saldo ya está dentro del cupo")
        metrics = [Metric(name="open_balance", value=e["open_balance_cop"], baseline=e["credit_limit_cop"],
                            unit="COP", threshold="saldo > cupo", query_id=q)] if e else []
    elif type == AlertType.receivables_concentration:
        active = bool(e) and (e["pct_total_overdue"] or 0) > RECEIVABLES_THRESHOLDS.pct_concentration
        text = (f"concentra el {number(e['pct_total_overdue'])}% de la cartera vencida" if active
                 else "ya no concentra más del 10% de la cartera vencida")
        metrics = [Metric(name="receivables_concentration", value=e["pct_total_overdue"] or 0, unit="%",
                            threshold="> 10% del vencido total", query_id=q)] if e else []
    else:
        active = bool(e) and (e["max_overdue_days"] or 0) > RECEIVABLES_THRESHOLDS.alert_overdue_days
        text = (f"todavía tiene facturas con {e['max_overdue_days']} días de vencidas" if active
                 else "ya no tiene facturas con más de 15 días de vencidas")
        metrics = [Metric(name="max_overdue_days", value=e["max_overdue_days"], unit="días",
                            threshold="> 15 días", query_id=q)] if e else []
    return active, text, metrics, status


def review_receivables(connection: psycopg.Connection, alert: Alert, execution: Date, horizon: int) -> Review:
    cutoff = execution + timedelta(days=horizon)
    customer_id = alert.entity.entity_id
    recovery = execute(connection, "arrears_policy_retrieval", ARREARS_POLICY_RETRIEVAL,
                            {"customer_id": customer_id, "execution": execution, "cutoff": cutoff})
    active, problem, problem_metrics, test = (
        _trend(connection, customer_id, cutoff) if alert.type == AlertType.growing_arrears
        else _receivables_status(connection, alert.type, customer_id, cutoff))
    r = rows(recovery)[0]
    payment = r["pct_recovered"] >= RECOVERED_THRESHOLD_PCT
    result = _result(payment, active, horizon)

    metrics = [
        Metric(name="pct_recovered", value=r["pct_recovered"], unit="%",
                threshold=f">= {RECOVERED_THRESHOLD_PCT}% de lo vencido al ejecutar", query_id=recovery.query_id),
        Metric(name="recovered_amount", value=r["recovered_amount_cop"], baseline=r["overdue_amount_at_execute_cop"],
                unit="COP", query_id=recovery.query_id),
    ]
    metrics += problem_metrics
    follow_up = ResultVerification(
        horizon_days=horizon, execution_date=execution, review_date=cutoff, result=result,
        label="pagó" if payment else "no pagó", active_problem=active,
        summary=(f"A {horizon} días de la ejecución recuperó {format_cop(r['recovered_amount_cop'])} de "
                 f"{format_cop(r['overdue_amount_at_execute_cop'])} vencidos ({number(r['pct_recovered'])}%) y {problem}."),
        metrics=metrics)
    return follow_up, [recovery, test]


def _result(success: bool, active: bool, horizon: int) -> FollowUpResult:
    if success and not active:
        return FollowUpResult.resolved
    return FollowUpResult.unresolved if horizon == HORIZONS[-1] else FollowUpResult.in_progress


def review_repurchase(snapshot, alert: Alert, execution: Date, horizon: int) -> Review:
    """The snapshot arrives at the horizon's cutoff: it only sees orders up to that date."""
    cutoff = execution + timedelta(days=horizon)
    customer_id = alert.entity.entity_id
    lines = [r for r in snapshot.customer_lines[customer_id] if execution < date(r["date"]) <= cutoff]
    days = sorted({date(r["date"]) for r in snapshot.by_customer[customer_id] if execution < date(r["date"]) <= cutoff})
    row = {"recompro": bool(days), "days_until_repurchase": (days[0] - execution).days if days else None,
            "sales_cop": round(sum(decimal(r["net_value"]) for r in lines)),
            "margin_cop": round(sum(decimal(r["net_value"]) - decimal(r["quantity"]) * decimal(r["unit_cost"])
                                    for r in lines))}
    repurchase = evidence("repurchase_result", cutoff, [row],
                         {"customer_id": customer_id, "start": str(execution), "end": str(cutoff)})
    if alert.detector.detector_id == "customer_deterioration":
        test = snapshot.query("churn_signals", customer_id)
        active = bool(signals(snapshot, customer_id)["num_signals"])
        problem = "sigue con señales de deterioro" if active else "ya no muestra señales de deterioro"
    else:
        test = snapshot.query("customer_activity", customer_id)
        active = bool(snapshot.activity(customer_id)["violates_cadence_rule"])
        problem = "sigue fuera de su cadencia de compra" if active else "volvió a su cadencia de compra"
    metrics = [
        Metric(name="recompro", value=float(row["recompro"]), unit="sí/no", query_id=repurchase.query_id),
        Metric(name="sales_from_execution", value=row["sales_cop"], unit="COP", query_id=repurchase.query_id),
        Metric(name="margin_from_execution", value=row["margin_cop"], unit="COP", query_id=repurchase.query_id),
    ]
    purchase = (f"volvió a comprar a los {row['days_until_repurchase']} días ({format_cop(row['sales_cop'])} en ventas)"
              if row["recompro"] else "no volvió a comprar")
    follow_up = ResultVerification(
        horizon_days=horizon, execution_date=execution, review_date=cutoff,
        result=_result(row["recompro"], active, horizon),
        label="recompró" if row["recompro"] else "no recompró", active_problem=active,
        summary=f"A {horizon} días de la ejecución {purchase} y {problem}.", metrics=metrics)
    return follow_up, [repurchase, test]


# Verifiers per alert type and data source: SQL over the views or snapshot at the cutoff (CSV or PostgreSQL).
SNAPSHOT_VERIFIERS: dict[AlertType, Callable[[Any, Alert, Date, int], Review]] = {
    AlertType.churning_customer: review_repurchase,
}

VERIFIERS: dict[AlertType, Callable[[psycopg.Connection, Alert, Date, int], Review]] = {
    type: review_receivables for type in RECEIVABLES_TYPES
}

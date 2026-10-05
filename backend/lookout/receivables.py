"""FIN-POL-004 receivables detectors besides the payment trend (spec 2026-10-02-mora-vigia-ml, section 3c).

- Overdue per bucket (section 4): to the Digest when the customer enters a bucket of more than 15 days. The bucket of more than
  60 days with material overdue goes to the Inbox: the policy orders blocking dispatches and escalating, it is a decision.
- Over credit limit (section 3): to the Digest if it also has invoices more than 15 days overdue.
- Concentration (section 5): more than 10% of the total overdue with material overdue; it is added to the customer's open
  arrears alert or goes to the Inbox.

A single sweep per day for all customers. Each customer's row is recorded as evidence with its
customer_id: the filter only acts in the final SELECT, so it is the same result as running it for that customer.
"""

import time
from dataclasses import dataclass
from datetime import date, datetime, timezone
from functools import partial
from typing import Any

import psycopg

from agents.actions import arrears_bucket
from adapters.db import column_names, english_cells
from agents.queries import recorded
from contracts.alert import (
    Alert, Inbox, StatusChange, Confidence, Detector, Entity, AlertStatus, Impact, Metric, ConfidenceLevel,
    PolicyRef, Severity, AlertType, EntityType, ImpactType,
)
from contracts.receivables import CustomerReceivables, ReceivablesControl, ReceivablesBucket
from contracts.query import RecordedQuery
from lookout.detection import Detection, Merge
from lookout.arrears import ARREARS_DETECTION, THRESHOLDS as ARREARS_THRESHOLDS, _params, number, format_cop

DETECTOR = Detector(detector_id="policy_receivables", detector_version="1.0")
RECEIVABLES_TYPES = (AlertType.growing_arrears, AlertType.overdue_receivables, AlertType.over_credit_limit,
                 AlertType.receivables_concentration)
DIGEST_BUCKETS = {"16_30": Severity.low, "31_60": Severity.medium, "over_60": Severity.high}
BUCKET_NAME = {"16_30": "16 a 30 días", "31_60": "31 a 60 días", "over_60": "más de 60 días"}


@dataclass(frozen=True)
class ReceivablesThresholds:
    alert_overdue_days: int = 15  # metricas.yaml: max_overdue_days > 15
    pct_concentration: float = 10  # FIN-POL-004 section 5
    # Team calibration, not policy: with little total overdue receivables, amounts of thousands of pesos exceeded
    # 10%. In the kit's year, 5 million leaves 3 of 8 concentrations and escalates 5 of 48 cases of more than 60 days.
    material_amount_cop: int = 5_000_000


THRESHOLDS = ReceivablesThresholds()

RECEIVABLES_STATUS = """
WITH pagado AS (
  SELECT factura_id, sum(valor) AS pagado FROM centinela.v_pagos WHERE fecha_pago <= %(corte)s GROUP BY 1),
abiertas AS (
  SELECT f.cliente_id, f.fecha_vencimiento, f.valor_total - coalesce(p.pagado, 0) AS saldo
  FROM centinela.v_facturas f LEFT JOIN pagado p USING (factura_id)
  WHERE f.fecha_factura <= %(corte)s AND f.valor_total > coalesce(p.pagado, 0)),
por_cliente AS (
  SELECT cliente_id, sum(saldo) AS abierto,
         coalesce(sum(saldo) FILTER (WHERE fecha_vencimiento < %(corte)s), 0) AS vencido,
         max(%(corte)s::date - fecha_vencimiento) AS max_dias_vencido
  FROM abiertas GROUP BY 1)
SELECT c.cliente_id, c.segmento, c.plazo_dias, c.cupo_credito AS cupo_cop,
       round(pc.abierto)::bigint AS saldo_abierto_cop,
       round(pc.vencido)::bigint AS saldo_vencido_cop,
       pc.max_dias_vencido,
       round(100 * pc.vencido / nullif((SELECT sum(vencido) FROM por_cliente), 0), 1) AS pct_vencido_total
FROM centinela.v_clientes_credito c JOIN por_cliente pc USING (cliente_id)
WHERE %(cliente_id)s::text IS NULL OR c.cliente_id = %(cliente_id)s
ORDER BY pc.vencido DESC
"""


def _base(alert_id: str, cutoff: date, row: dict[str, Any], query: RecordedQuery) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    return {
        "alert_id": alert_id,
        "entity": Entity(entity_type=EntityType.customer, entity_id=row["customer_id"],
                           label=f"Cliente {row['customer_id']} · {row['segment']}"),
        "confidence": Confidence(value=0.85, level=ConfidenceLevel.high,
                               reason="Saldos y días calculados de las facturas abiertas al corte"),
        "evidence_refs": [query.query_id],
        "detector": DETECTOR,
        "simulated_date": cutoff,
        "status": AlertStatus.new,
        "statuses_history": [StatusChange(status=AlertStatus.new, actor="lookout", at=now)],
        "created_at": now,
    }


def _max_days(row: dict[str, Any], query: RecordedQuery) -> Metric:
    return Metric(name="max_overdue_days", value=row["max_overdue_days"], unit="días",
                   threshold="tramos de 15, 30 y 60 días (FIN-POL-004 sección 4)", query_id=query.query_id)


def _concentration(row: dict[str, Any], query: RecordedQuery) -> Metric:
    return Metric(name="receivables_concentration", value=row["pct_total_overdue"], unit="%",
                   threshold="> 10% del vencido total (FIN-POL-004 sección 5)", query_id=query.query_id)


def overdue_alert(alert_id: str, cutoff: date, row: dict[str, Any], bucket: str, query: RecordedQuery,
                   cause_key: str, inbox: Inbox) -> Alert:
    return Alert(
        **_base(alert_id, cutoff, row, query),
        type=AlertType.overdue_receivables, cause_key=cause_key,
        title=(f"{row['customer_id']} tiene {format_cop(row['overdue_balance_cop'])} vencidos y su factura más "
                f"atrasada lleva {row['max_overdue_days']} días"),
        severity=DIGEST_BUCKETS[bucket], inbox=inbox,
        impact=Impact(amount_cop=row["overdue_balance_cop"], impact_type=ImpactType.at_risk,
                        formula_id="overdue_balance", query_ids=[query.query_id]),
        metrics=[_max_days(row, query),
                  Metric(name="overdue_balance", value=row["overdue_balance_cop"], unit="COP",
                          threshold=f"tramo de {BUCKET_NAME[bucket]}", query_id=query.query_id)],
        policy_refs=[PolicyRef(code="FIN-POL-004", section="4")],
    )


def over_credit_limit_alert(alert_id: str, cutoff: date, row: dict[str, Any], query: RecordedQuery) -> Alert:
    return Alert(
        **_base(alert_id, cutoff, row, query),
        type=AlertType.over_credit_limit, cause_key=f"customer:{row['customer_id']}",
        title=(f"{row['customer_id']} debe {format_cop(row['open_balance_cop'])} con un cupo de "
                f"{format_cop(row['credit_limit_cop'])} y tiene facturas con {row['max_overdue_days']} días de vencidas"),
        severity=Severity.medium, inbox=Inbox.digest,
        impact=Impact(amount_cop=row["open_balance_cop"] - row["credit_limit_cop"], impact_type=ImpactType.at_risk,
                        formula_id="excess_over_credit_limit", query_ids=[query.query_id]),
        metrics=[Metric(name="open_balance", value=row["open_balance_cop"], baseline=row["credit_limit_cop"],
                          unit="COP", threshold="saldo > cupo (FIN-POL-004 sección 3)", query_id=query.query_id),
                  _max_days(row, query)],
        policy_refs=[PolicyRef(code="FIN-POL-004", section="3")],
    )


def concentration_alert(alert_id: str, cutoff: date, row: dict[str, Any], query: RecordedQuery) -> Alert:
    return Alert(
        **_base(alert_id, cutoff, row, query),
        type=AlertType.receivables_concentration, cause_key=f"customer:{row['customer_id']}",
        title=(f"{row['customer_id']} concentra el {number(row['pct_total_overdue'])}% de la "
                f"cartera vencida con {format_cop(row['overdue_balance_cop'])}"),
        severity=Severity.critical, inbox=Inbox.inbox,
        impact=Impact(amount_cop=row["overdue_balance_cop"], impact_type=ImpactType.at_risk,
                        formula_id="overdue_balance", query_ids=[query.query_id]),
        metrics=[_concentration(row, query), _max_days(row, query)],
        policy_refs=[PolicyRef(code="FIN-POL-004", section="5")],
    )


def detect_receivables(connection: psycopg.Connection, cutoff: date, thresholds: ReceivablesThresholds = THRESHOLDS) -> list[Detection]:
    start = time.perf_counter()
    cursor = connection.execute(RECEIVABLES_STATUS, {"cutoff": cutoff, "customer_id": None})
    columns = column_names(cursor)
    detections = []
    for raw in map(english_cells, cursor.fetchall()):
        row = dict(zip(columns, raw))
        overdue = (row["max_overdue_days"] or 0) > thresholds.alert_overdue_days
        material = row["overdue_balance_cop"] >= thresholds.material_amount_cop
        concentrates = (material and row["pct_total_overdue"] is not None
                     and row["pct_total_overdue"] > thresholds.pct_concentration)
        over_credit_limit = overdue and row["open_balance_cop"] > row["credit_limit_cop"]
        if not (overdue or concentrates):
            continue
        query = recorded("receivables_status", RECEIVABLES_STATUS, {"cutoff": cutoff, "customer_id": row["customer_id"]},
                              columns, [raw], start)
        row = dict(zip(query.columns, query.rows[0]))
        customer = f"customer:{row['customer_id']}"
        covered = (AlertType.growing_arrears, customer)
        if overdue:
            bucket = arrears_bucket(row["max_overdue_days"])
            # Own key when escalating: a case that was already in the Digest below the amount also reaches the Inbox.
            scale = bucket == "over_60" and material
            key = f"{customer}:bucket:{bucket}" + (":escalado" if scale else "")
            detections.append(Detection(
                type=AlertType.overdue_receivables, cause_key=key, queries=[query],
                assemble=partial(overdue_alert, cutoff=cutoff, row=row, bucket=bucket, query=query, cause_key=key,
                              inbox=Inbox.inbox if scale else Inbox.digest),
                suppressed_by=covered))
        if over_credit_limit:
            detections.append(Detection(
                type=AlertType.over_credit_limit, cause_key=customer, queries=[query],
                assemble=partial(over_credit_limit_alert, cutoff=cutoff, row=row, query=query), suppressed_by=covered))
        if concentrates:
            detections.append(Detection(
                type=AlertType.receivables_concentration, cause_key=customer, queries=[query],
                assemble=partial(concentration_alert, cutoff=cutoff, row=row, query=query),
                merge=Merge(type=AlertType.growing_arrears, cause_key=customer,
                              metrics=[_concentration(row, query)], severity=Severity.critical,
                              policy_refs=[PolicyRef(code="FIN-POL-004", section="5")])))
    return detections


RECEIVABLES_BUCKETS = """
WITH pagado AS (
  SELECT factura_id, sum(valor) AS pagado FROM centinela.v_pagos WHERE fecha_pago <= %(corte)s GROUP BY 1),
abiertas AS (
  SELECT f.cliente_id, %(corte)s::date - f.fecha_vencimiento AS dias, f.valor_total - coalesce(p.pagado, 0) AS saldo
  FROM centinela.v_facturas f LEFT JOIN pagado p USING (factura_id)
  WHERE f.fecha_factura <= %(corte)s AND f.valor_total > coalesce(p.pagado, 0))
SELECT CASE WHEN dias <= 0 THEN 'al_dia' WHEN dias <= 15 THEN '1_15' WHEN dias <= 30 THEN '16_30'
            WHEN dias <= 60 THEN '31_60' ELSE 'mas_60' END AS tramo,
       round(sum(saldo))::bigint AS saldo_cop, count(*) AS facturas, count(DISTINCT cliente_id) AS clientes
FROM abiertas GROUP BY 1
"""
BUCKETS_ORDER = ("on_time", "1_15", "16_30", "31_60", "over_60")


def _rows(connection: psycopg.Connection, query: str, parameters: dict[str, Any]) -> list[dict[str, Any]]:
    cursor = connection.execute(query, parameters)
    columns = column_names(cursor)
    return [dict(zip(columns, english_cells(row))) for row in cursor.fetchall()]


def _decimal(value: Any) -> float | None:
    return None if value is None else float(value)


def receivables_control(connection: psycopg.Connection, cutoff: date, alerts: dict[str, list[str]],
                    thresholds: ReceivablesThresholds = THRESHOLDS) -> ReceivablesControl:
    """Snapshot of the receivables at the cutoff with the same thresholds as the Lookout; `alerts` are the cases per customer."""
    status = _rows(connection, RECEIVABLES_STATUS, {"cutoff": cutoff, "customer_id": None})
    trend = {f["customer_id"]: f for f in _rows(connection, ARREARS_DETECTION, _params(cutoff, None, ARREARS_THRESHOLDS))}
    buckets = {f["bucket"]: f for f in _rows(connection, RECEIVABLES_BUCKETS, {"cutoff": cutoff})}
    customers = []
    for f in status:
        t = trend.get(f["customer_id"], {})
        customer = CustomerReceivables(
            customer_id=f["customer_id"], segment=f["segment"], open_balance_cop=f["open_balance_cop"],
            overdue_balance_cop=f["overdue_balance_cop"], max_overdue_days=f["max_overdue_days"],
            bucket=arrears_bucket(f["max_overdue_days"]) or "on_time", credit_limit_cop=f["credit_limit_cop"],
            over_credit_limit=f["open_balance_cop"] > f["credit_limit_cop"], pct_total_overdue=_decimal(f["pct_total_overdue"]),
            median_historical_payment_days=_decimal(t.get("median_historical_payment_days")),
            median_recent_payment_days=_decimal(t.get("median_recent_payment_days")),
            trend=bool(t.get("exceeds_threshold")), alert_ids=alerts.get(f["customer_id"], []))
        triggers = ((customer.max_overdue_days or 0) > thresholds.alert_overdue_days or customer.over_credit_limit or customer.trend
                   or (customer.pct_total_overdue or 0) > thresholds.pct_concentration or customer.alert_ids)
        if triggers:
            customers.append(customer)
    return ReceivablesControl(
        cutoff_date=cutoff, total_overdue_cop=sum(f["overdue_balance_cop"] for f in status),
        customers_over_15=sum((c.max_overdue_days or 0) > thresholds.alert_overdue_days for c in customers),
        customers_over_credit_limit=sum(c.over_credit_limit for c in customers),
        customers_over_concentration=sum((c.pct_total_overdue or 0) > thresholds.pct_concentration for c in customers),
        trend_customers=sum(c.trend for c in customers),
        buckets=[ReceivablesBucket(bucket=n, balance_cop=buckets[n]["balance_cop"], invoices=buckets[n]["invoices"],
                             customers=buckets[n]["customers"]) if n in buckets
                else ReceivablesBucket(bucket=n, balance_cop=0, invoices=0, customers=0) for n in BUCKETS_ORDER],
        customers=sorted(customers, key=lambda c: -c.overdue_balance_cop))

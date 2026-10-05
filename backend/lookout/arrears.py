"""Growing arrears detector (FIN-POL-004 section 5; spec 2026-10-02-mora-vigia-ml).

Compares the median payment days of "mature" recent invoices with the customer's history. A recent invoice
is mature if 1.5 times the usual payment days have passed since its issue: if it is still open, its elapsed
days already exceed the threshold and count as a lower bound. This avoids survivorship bias (trap 3
of the plan): the recent invoices of a slow customer are not paid yet.
"""

from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from functools import partial

import psycopg

from agents.actions import rows
from agents.queries import CUSTOMER_EXPOSURE, execute
from contracts.alert import (
    Alert, Inbox, StatusChange, Confidence, Detector, Entity, AlertStatus, Impact, Metric, ConfidenceLevel,
    PolicyRef, Severity, AlertType, EntityType, ImpactType,
)
from contracts.query import RecordedQuery
from lookout.detection import Detection

DETECTOR = Detector(detector_id="trend_arrears", detector_version="1.0")


@dataclass(frozen=True)
class ArrearsThresholds:
    increase_factor: float = 1.5  # FIN-POL-004 section 5: more than 50% versus its history
    base_from_days: int = 365
    base_until_days: int = 120
    recent_window_days: int = 30
    min_base_invoices: int = 5
    min_recent_invoices: int = 4
    # Critical severity: most overdue invoice in the last bucket or receivables concentration (FIN-POL-004 section 5).
    overdue_days_max_critical: int = 60
    critical_pct_total_overdue: float = 10


THRESHOLDS = ArrearsThresholds()

ARREARS_DETECTION = """
WITH pagos AS (
  SELECT factura_id, max(fecha_pago) AS fecha_pago FROM centinela.v_pagos WHERE fecha_pago <= %(corte)s GROUP BY 1),
f AS (
  SELECT f.cliente_id, f.fecha_factura, p.fecha_pago IS NULL AS abierta,
         coalesce(p.fecha_pago, %(corte)s::date) - f.fecha_factura AS dias
  FROM centinela.v_facturas f LEFT JOIN pagos p USING (factura_id)
  WHERE f.fecha_factura <= %(corte)s AND (%(cliente_id)s::text IS NULL OR f.cliente_id = %(cliente_id)s)),
base AS (
  SELECT cliente_id, percentile_cont(0.5) WITHIN GROUP (ORDER BY dias) AS mediana, count(*) AS facturas
  FROM f
  WHERE NOT abierta AND fecha_factura BETWEEN %(corte)s::date - %(base_desde_dias)s AND %(corte)s::date - %(base_hasta_dias)s
  GROUP BY 1),
reciente AS (
  SELECT f.cliente_id, percentile_cont(0.5) WITHIN GROUP (ORDER BY f.dias) AS mediana, count(*) AS facturas,
         count(*) FILTER (WHERE f.abierta) AS abiertas
  FROM f JOIN base b USING (cliente_id)
  WHERE f.fecha_factura <= %(corte)s::date - ceil(%(factor_aumento)s * b.mediana)::int
    AND f.fecha_factura > %(corte)s::date - ceil(%(factor_aumento)s * b.mediana)::int - %(ventana_reciente_dias)s
  GROUP BY 1)
SELECT b.cliente_id,
       round(b.mediana::numeric, 1) AS mediana_dias_pago_historica,
       b.facturas AS facturas_historicas,
       round(r.mediana::numeric, 1) AS mediana_dias_pago_reciente,
       r.facturas AS facturas_recientes,
       r.abiertas AS facturas_recientes_abiertas,
       round((100 * (r.mediana / b.mediana - 1))::numeric, 1) AS aumento_pct,
       (b.facturas >= %(min_facturas_base)s AND r.facturas >= %(min_facturas_recientes)s
        AND r.mediana > %(factor_aumento)s * b.mediana) AS supera_umbral
FROM base b JOIN reciente r USING (cliente_id)
ORDER BY aumento_pct DESC
"""


def _params(cutoff: date, customer_id: str | None, thresholds: ArrearsThresholds) -> dict:
    fields = asdict(thresholds)
    return {"cutoff": cutoff, "customer_id": customer_id,
            **{k: fields[k] for k in ("increase_factor", "base_from_days", "base_until_days", "recent_window_days",
                                      "min_base_invoices", "min_recent_invoices")}}


def detection_query(connection: psycopg.Connection, customer_id: str, cutoff: date,
                       thresholds: ArrearsThresholds = THRESHOLDS) -> RecordedQuery:
    """The detection of a customer as a recorded query: the alert cites it and the Analyst receives it."""
    return execute(connection, "arrears_detection", ARREARS_DETECTION, _params(cutoff, customer_id, thresholds))


def number(value: float) -> str:
    return str(int(value)) if value == int(value) else f"{value:.1f}".replace(".", ",")


def format_cop(amount: int) -> str:
    return "$ " + f"{amount:,}".replace(",", ".")


def arrears_alert(alert_id: str, cutoff: date, detection: RecordedQuery, exposure: RecordedQuery,
                thresholds: ArrearsThresholds = THRESHOLDS) -> Alert:
    """Builds the alert from a template: each figure comes from one of the two cited queries."""
    d, e = rows(detection)[0], rows(exposure)[0]
    critical = (e["max_overdue_days"] > thresholds.overdue_days_max_critical
               or e["pct_total_overdue"] > thresholds.critical_pct_total_overdue)
    high_confidence = d["recent_invoices"] >= 2 * thresholds.min_recent_invoices
    now = datetime.now(timezone.utc)
    return Alert(
        alert_id=alert_id,
        type=AlertType.growing_arrears,
        entity=Entity(entity_type=EntityType.customer, entity_id=d["customer_id"],
                        label=f"Cliente {d['customer_id']} · {e['segment']}"),
        cause_key=f"customer:{d['customer_id']}",
        title=(f"{d['customer_id']} pasó de pagar en {number(d['median_historical_payment_days'])} a "
                f"{number(d['median_recent_payment_days'])} días y tiene {format_cop(e['overdue_balance_cop'])} vencidos"),
        severity=Severity.critical if critical else Severity.high,
        inbox=Inbox.inbox,
        impact=Impact(amount_cop=e["overdue_balance_cop"], impact_type=ImpactType.at_risk, formula_id="overdue_balance",
                        query_ids=[exposure.query_id]),
        confidence=Confidence(
            value=0.85 if high_confidence else 0.6,
            level=ConfidenceLevel.high if high_confidence else ConfidenceLevel.medium,
            reason=(f"Mediana de {d['recent_invoices']} facturas recientes frente a "
                    f"{d['historical_invoices']} de su histórico")),
        metrics=[
            Metric(name="median_payment_days", value=d["median_recent_payment_days"],
                    baseline=d["median_historical_payment_days"], unit="días",
                    threshold="aumento > 50% vs. histórico", query_id=detection.query_id),
            Metric(name="pct_total_overdue", value=e["pct_total_overdue"], unit="%",
                    threshold="> 10% del vencido total", query_id=exposure.query_id),
            Metric(name="open_balance", value=e["open_balance_cop"], baseline=e["credit_limit_cop"], unit="COP",
                    threshold="saldo > cupo", query_id=exposure.query_id),
            Metric(name="max_overdue_days", value=e["max_overdue_days"], unit="días",
                    threshold="tramos de 15, 30 y 60 días", query_id=exposure.query_id),
        ],
        evidence_refs=[detection.query_id, exposure.query_id],
        policy_refs=[PolicyRef(code="FIN-POL-004", section="5"), PolicyRef(code="FIN-POL-004", section="4")],
        detector=DETECTOR,
        simulated_date=cutoff,
        status=AlertStatus.new,
        statuses_history=[StatusChange(status=AlertStatus.new, actor="lookout", at=now)],
        created_at=now,
    )


def detect_arrears(connection: psycopg.Connection, cutoff: date, thresholds: ArrearsThresholds = THRESHOLDS) -> list[Detection]:
    cursor = connection.execute(ARREARS_DETECTION, _params(cutoff, None, thresholds))
    marked = [row[0] for row in cursor.fetchall() if row[-1]]
    detections = []
    for customer_id in marked:
        detection = detection_query(connection, customer_id, cutoff, thresholds)
        exposure = execute(connection, "customer_exposure", CUSTOMER_EXPOSURE, {"customer_id": customer_id, "cutoff": cutoff})
        if not exposure.rows:
            continue  # pays late but owes nothing today: without money at risk there is no alert (precision over volume)
        detections.append(Detection(
            type=AlertType.growing_arrears, cause_key=f"customer:{customer_id}", queries=[detection, exposure],
            assemble=partial(arrears_alert, cutoff=cutoff, detection=detection, exposure=exposure, thresholds=thresholds)))
    return detections

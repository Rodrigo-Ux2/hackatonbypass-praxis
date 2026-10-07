"""Scenario registry: adding an alert type means registering its queries, actions and policies here,
without touching the graph. Guide: docs/guia-agregar-escenario.md."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import psycopg

from agents.actions import arrears_alternatives
from agents import discounts, margin, stockout
from agents.queries import arrears_queries
from agents.policies import END_POL_004, COM_POL_002, OPE_POL_007, Excerpt
from agents.retention import retention_alternatives
from agents.arrears_risk import arrears_risk
from data.arrears import queries as snapshot_arrears_queries
from contracts.alert import Alert, AlertType
from contracts.query import RecordedQuery
from contracts.package import Alternative
from lookout.arrears import detection_query


@dataclass(frozen=True)
class Scenario:
    type: AlertType
    context: str
    policies: tuple[Excerpt, ...]
    queries: Callable[[psycopg.Connection, Alert], list[RecordedQuery]]
    alternatives: Callable[[dict[str, RecordedQuery]], list[Alternative]]
    # Evidence computed on the snapshot at the cutoff (CSV or views), without the scenario's own SQL.
    from_snapshot: Callable[[Any, Alert], list[RecordedQuery]] | None = None
    # With a database it uses `queries` (SQL) and the snapshot is only a fallback without a database.
    prefers_sql: bool = False
    # Additional questions for the evaluator: (alternatives, queries) -> (state, noul questions).
    questions_jev: Callable[[list[Alternative], dict[str, RecordedQuery]], tuple[dict, dict]] | None = None


RECEIVABLES_EVIDENCE = (
    "arrears_detection es la tendencia de pago: mediana de días de pago de facturas recientes frente al histórico. "
    "ml_arrears_risk y ml_risk_factors son un modelo estadístico entrenado con el historial de facturas hasta el "
    "día de corte: es evidencia de apoyo, no prueba. Si lo citas, preséntalo como probabilidad estimada por el modelo, "
    "con su puesto entre los clientes; si dice without_model, no lo uses.")


def _receivables_queries(connection: psycopg.Connection, alert: Alert) -> list[RecordedQuery]:
    """Same evidence for all receivables cases of a customer: trend, aging, exposure and model."""
    customer, cutoff = alert.entity.entity_id, alert.simulated_date
    base = receivables_observations(connection, alert)
    try:
        return [*base, *arrears_risk(connection, customer, cutoff)]
    except Exception as error:
        from agents.queries import recorded
        from time import perf_counter
        return [*base, recorded('ml_arrears_risk', 'optional-provider-unavailable-v1',
            {'customer_id': customer, 'cutoff': cutoff}, ['status', 'reason'],
            [['unavailable', type(error).__name__]], perf_counter())]


def receivables_observations(connection, alert):
    return [detection_query(connection, alert.entity.entity_id, alert.simulated_date),
            *arrears_queries(connection, alert.entity.entity_id, alert.simulated_date)]


def _receivables(type: AlertType, context: str) -> Scenario:
    return Scenario(type=type, context=f"{context} {RECEIVABLES_EVIDENCE}", policies=END_POL_004,
                     queries=_receivables_queries, alternatives=arrears_alternatives,
                     from_snapshot=snapshot_arrears_queries, prefers_sql=True)


SCENARIOS: dict[AlertType, Scenario] = {
    AlertType.churning_customer: Scenario(
        type=AlertType.churning_customer,
        context=("Caso comercial independiente: interrupción o deterioro parcial, no abandono confirmado. "
                  "La mora tiene su propio expediente. Investiga relaciones sin asumir causalidad. "
                  "Distingue actividad residual, ticket, frecuencia, mezcla y migración interna; "
                  "un cambio de canal o vendedor con continuidad total no demuestra fuga. "
                  "No confirmes estacionalidad anual con un solo ciclo. Cohortes compartidas no prueban "
                  "responsabilidad del vendedor/proveedor ni bajas simultáneas. Explica consecuencias posibles "
                  "del hecho y de cada sugerencia, supuestos y evidencia faltante. Si la causa no se encuentra, "
                  "indica investigar y seguir si el patrón persiste o se extiende; no inventes una explicación. "
                  "No hay CRM, motivo de salida ni evidencia causal: etiqueta la causa como hipótesis o desconocida. "
                  "Una aprobación no demuestra éxito; una exposición no es recuperación garantizada."),
        policies=(*END_POL_004, *COM_POL_002, *OPE_POL_007),
        queries=lambda connection, alert: [],  # CustomerEvidence provides metrics and tools at the cutoff.
        alternatives=retention_alternatives,
    ),
    AlertType.discount_outside_policy: Scenario(
        type=AlertType.discount_outside_policy,
        context=discounts.CONTEXT,
        policies=COM_POL_002,
        queries=lambda connection, alert: [],
        alternatives=discounts.discounts_alternatives,
        from_snapshot=discounts.evidence,
    ),
    AlertType.erosion_margin: Scenario(
        type=AlertType.erosion_margin,
        context=margin.MARGIN_CONTEXT,
        policies=(*OPE_POL_007, *COM_POL_002),
        queries=lambda connection, alert: [],
        alternatives=margin.margin_alternatives,
        from_snapshot=margin.evidence,
    ),
    AlertType.stockout_stock: Scenario(
        type=AlertType.stockout_stock,
        context=stockout.CONTEXT,
        policies=OPE_POL_007,
        queries=lambda connection, alert: [],
        alternatives=stockout.stockout_alternatives,
        from_snapshot=stockout.evidence,
        questions_jev=stockout.questions_jev,
    ),
    AlertType.price_outside_list: Scenario(
        type=AlertType.price_outside_list,
        context=margin.PRICE_CONTEXT,
        policies=(*OPE_POL_007, *COM_POL_002),
        queries=lambda connection, alert: [],
        alternatives=margin.margin_alternatives,
        from_snapshot=margin.evidence,
    ),
    # Receivables: SQL evidence (trend, aging, exposure and ML model); the snapshot only without a database.
    **{e.type: e for e in (
        _receivables(AlertType.growing_arrears,
                 "Un cliente paga cada vez más tarde frente a su propio histórico. Interesa si el deterioro es sostenido, "
                 "cuánto saldo está vencido y en qué tramo, si sigue comprando y si supera su cupo."),
        _receivables(AlertType.overdue_receivables,
                 "Un cliente entró a un tramo de mora de más de 15 días (FIN-POL-004 sección 4) sin alerta de tendencia: "
                 "puede ser un atraso puntual o una factura aislada sin pagar. Interesa cuánto está vencido, en qué "
                 "tramo, si es un patrón o un caso aislado, y qué acción manda la política para ese tramo."),
        _receivables(AlertType.over_credit_limit,
                 "El saldo abierto de un cliente supera su cupo de crédito y tiene facturas con más de 15 días vencidas. "
                 "La política (FIN-POL-004 sección 3) no permite pedidos que dejen el saldo sobre el cupo sin aprobación "
                 "de la Dirección Financiera. Interesa cuánto excede el cupo, cuánto está vencido y si sigue comprando."),
        _receivables(AlertType.receivables_concentration,
                 "Un cliente concentra más del 10% de toda la cartera vencida de la empresa (FIN-POL-004 sección 5), sin "
                 "alerta de tendencia abierta. Interesa cuánto pesa en el vencido total, en qué tramo está y el riesgo "
                 "de que no pague."),
    )},
}

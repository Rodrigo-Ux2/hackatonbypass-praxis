"""Actions the credit policy allows per arrears bucket (FIN-POL-004) and their impact, computed in Python."""

from dataclasses import dataclass
from typing import Any

from contracts.query import RecordedQuery
from contracts.package import Alternative, ExpectedImpact

BUCKETS = ("1_15", "16_30", "31_60", "over_60")
MAX_ALTERNATIVES = 3  # cap of the Decision Package contract


@dataclass(frozen=True)
class ArrearsAction:
    action_id: str
    bucket: str
    description: str
    owner: str
    allowed_by: str


ARREARS_ACTIONS = (
    ArrearsAction("payment_reminder", "1_15", "Enviar recordatorio de pago por escrito con copia al vendedor.",
               "Analista de cartera", "FIN-POL-004 secciones 4 y 6, tramo 1 a 15 días"),
    ArrearsAction("payment_agreement_call", "16_30", "Llamar al cliente, acordar un plan de pago y alertar al vendedor.",
               "Analista de cartera y vendedor", "FIN-POL-004 sección 4, tramo 16 a 30 días"),
    ArrearsAction("cash_only_orders", "31_60", "Pasar los pedidos nuevos del cliente a contado hasta normalizar la cartera.",
               "Jefe de cartera", "FIN-POL-004 sección 4, tramo 31 a 60 días"),
    ArrearsAction("dispatches_block", "over_60", "Bloquear despachos y escalar el caso a la Dirección Financiera.",
               "Dirección Financiera", "FIN-POL-004 sección 4, más de 60 días"),
)
REVIEW_CREDIT_LIMIT = ArrearsAction("review_credit_limit", "", "Revisar el cupo de crédito del cliente con la Dirección Financiera.",
                          "Dirección Financiera", "FIN-POL-004 sección 3, saldo abierto sobre el cupo")


def arrears_bucket(max_overdue_days: int | None) -> str | None:
    if max_overdue_days is None or max_overdue_days <= 0:
        return None
    if max_overdue_days <= 15:
        return "1_15"
    if max_overdue_days <= 30:
        return "16_30"
    if max_overdue_days <= 60:
        return "31_60"
    return "over_60"


def rows(query: RecordedQuery) -> list[dict[str, Any]]:
    return [dict(zip(query.columns, row)) for row in query.rows]


def by_name(queries: dict[str, RecordedQuery], name: str) -> RecordedQuery:
    for query in queries.values():
        if query.name == name:
            return query
    raise KeyError(f"Falta la consulta {name} en la evidencia")


def _alternative(action: ArrearsAction, parameters: dict[str, Any], amount: int, formula_id: str,
                 query_id: str, assumption: str) -> Alternative:
    return Alternative(
        action_id=action.action_id, description=action.description, parameters=parameters,
        expected_impact=ExpectedImpact(amount_cop=amount, formula_id=formula_id, assumptions=[assumption], query_ids=[query_id]),
        allowed_by=action.allowed_by, owner=action.owner,
    )


def arrears_alternatives(queries: dict[str, RecordedQuery]) -> list[Alternative]:
    """Action for the current bucket first, then credit limit review if applicable, then the earlier buckets."""
    exposure_q = by_name(queries, "customer_exposure")
    aging_q = by_name(queries, "receivables_aging")
    exposure = rows(exposure_q)[0]
    balances = {f["bucket"]: f["balance_cop"] for f in rows(aging_q)}
    parameters = {"customer_id": exposure["customer_id"]}

    candidates: list[Alternative] = []
    bucket = arrears_bucket(exposure["max_overdue_days"])
    if bucket:
        reached = BUCKETS[: BUCKETS.index(bucket) + 1]
        for action in sorted((a for a in ARREARS_ACTIONS if a.bucket in reached), key=lambda a: -BUCKETS.index(a.bucket)):
            balance = balances.get(action.bucket, 0)
            if balance > 0:
                candidates.append(_alternative(
                    action, parameters, balance, f"saldo_tramo_{action.bucket}", aging_q.query_id,
                    "Saldo del tramo según la antigüedad de facturas abiertas al corte"))
    excess = exposure["open_balance_cop"] - exposure["credit_limit_cop"]
    if excess > 0:
        candidates.insert(1, _alternative(
            REVIEW_CREDIT_LIMIT, parameters, excess, "excess_over_credit_limit", exposure_q.query_id,
            "Saldo abierto menos cupo de crédito al corte"))
    if not candidates and any(q.name=='arrears_rule' for q in queries.values()):
        candidates.append(Alternative(action_id='payment_review', description='Investigar el deterioro del pago con Cartera y el vendedor.',
            parameters=parameters, owner='Cartera', allowed_roles=['management','receivables'],
            allowed_by='FIN-POL-004 sección 5; diagnóstico sin modificar condiciones',
            expected_impact=ExpectedImpact(formula_id='benefit_not_estimable_without_results',
                query_ids=[exposure_q.query_id], nature='not_quantified'),
            risks=['Los pagos observados excluyen facturas todavía impagas.']))
    for a in candidates:
        a.allowed_roles=['management','receivables']
        a.expected_impact.nature='exposure_not_benefit'
        a.expected_impact.assumptions.append('La acción no garantiza recuperar este saldo.')
    return candidates[:MAX_ALTERNATIVES]

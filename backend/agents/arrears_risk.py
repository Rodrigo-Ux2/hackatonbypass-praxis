"""Arrears risk with ML, delivered as evidence (spec 2026-10-02-mora-vigia-ml; plan, section 13).

Logistic regression trained on every analysis with the data up to the cutoff. Weak label of FIN-POL-004: the
invoice ended up more than 15 days overdue. The features of each example use only what was known on the day of
the invoice, so the model respects the simulated clock. It creates no alerts and does not change the Inbox order.
"""

import time
from dataclasses import dataclass
from datetime import date
from typing import Any

import numpy as np
import psycopg
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import StandardScaler

from agents.queries import recorded
from contracts.query import RecordedQuery

VERSION_VARIABLES = "mora-ml-1"
LABEL_DAYS = 15  # FIN-POL-004 section 4: from 16 days overdue it escalates from a reminder to a call
WINDOW_DAYS = 365
VALIDATION_DAYS = 60
MIN_EXAMPLES = 200
MIN_POSITIVE = 20

FACTORS = (
    "Días de retraso promedio de los pagos de los últimos 90 días",
    "Días de retraso promedio de los pagos de 90 a 365 días atrás",
    "Cambio del retraso reciente frente al previo, en días",
    "Saldo vencido como porcentaje del cupo",
    "Saldo abierto como porcentaje del cupo",
    "Días de vencida de la factura más atrasada",
    "Plazo de pago en días",
)

# ponytail: an invoice counts as paid on the date of its last payment; the kit has no partial payments.
INVOICES_HISTORY = """
WITH pagos AS (
  SELECT factura_id, max(fecha_pago) AS fecha_pago FROM centinela.v_pagos WHERE fecha_pago <= %(corte)s GROUP BY 1)
SELECT f.cliente_id, c.plazo_dias, c.cupo_credito, f.fecha_factura, f.fecha_vencimiento, f.valor_total, p.fecha_pago
FROM centinela.v_facturas f
JOIN centinela.v_clientes_credito c USING (cliente_id)
LEFT JOIN pagos p USING (factura_id)
WHERE f.fecha_factura <= %(corte)s AND f.fecha_factura > %(corte)s::date - 2 * %(ventana)s
ORDER BY f.cliente_id, f.fecha_factura
"""


@dataclass
class History:
    """Invoices of a customer at the cutoff, with dates as ordinals; `payment` is infinite if it was still open."""
    term: float
    credit_limit: float
    issuance: np.ndarray
    due_date: np.ndarray
    payment: np.ndarray
    value: np.ndarray


@dataclass
class Evaluation:
    model: Pipeline
    probabilities: dict[str, float]
    variables: dict[str, np.ndarray]
    auc_validation: float | None
    examples: int
    positive: int


def group(rows: list[tuple]) -> dict[str, History]:
    """Rows of INVOICES_HISTORY to one history per customer."""
    by_customer: dict[str, list[tuple]] = {}
    for row in rows:
        by_customer.setdefault(row[0], []).append(row)
    histories = {}
    for customer_id, own in by_customer.items():
        histories[customer_id] = History(
            term=float(own[0][1]), credit_limit=float(max(own[0][2], 1)),
            issuance=np.array([f[3].toordinal() for f in own], dtype=float),
            due_date=np.array([f[4].toordinal() for f in own], dtype=float),
            payment=np.array([f[6].toordinal() if f[6] else np.inf for f in own], dtype=float),
            value=np.array([float(f[5]) for f in own]))
    return histories


def variables(h: History, points: np.ndarray) -> np.ndarray:
    """One row per point in time, in the order of FACTORS, with only what was known that day."""
    t = points[:, None]
    paid = h.payment <= t
    delay = h.payment - h.due_date

    def avg(mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        n = mask.sum(axis=1)
        total_sum = np.where(mask, delay, 0.0).sum(axis=1)
        return np.divide(total_sum, n, out=np.zeros(len(points)), where=n > 0), n > 0

    recent, has_recent = avg(paid & (h.payment > t - 90))
    previous, has_previous = avg((h.payment <= t - 90) & (h.payment > t - WINDOW_DAYS))
    open = (h.issuance < t) & ~paid
    overdue = open & (h.due_date < t)
    return np.column_stack([
        recent,
        previous,
        np.where(has_recent & has_previous, recent - previous, 0.0),
        100 * np.where(overdue, h.value, 0.0).sum(axis=1) / h.credit_limit,
        100 * np.where(open, h.value, 0.0).sum(axis=1) / h.credit_limit,
        np.where(overdue, t - h.due_date, 0.0).max(axis=1),
        np.full(len(points), h.term),
    ])


def examples(h: History, cutoff: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Invoices whose label is already known at the cutoff: features on the issue day, label and issue day."""
    known = (h.due_date <= cutoff - LABEL_DAYS - 1) & (h.issuance > cutoff - WINDOW_DAYS)
    issuance = h.issuance[known]
    label = (np.minimum(h.payment[known], cutoff) - h.due_date[known]) > LABEL_DAYS
    return variables(h, issuance), label.astype(int), issuance


def _model() -> Pipeline:
    return make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))


def evaluate(histories: dict[str, History], cutoff: date) -> Evaluation | str:
    """Trains, validates on the last 60 days of examples and scores each customer at the cutoff. If it cannot, the reason."""
    day = cutoff.toordinal()
    parts = [examples(h, day) for h in histories.values()]
    x = np.vstack([p[0] for p in parts]) if parts else np.empty((0, len(FACTORS)))
    y = np.concatenate([p[1] for p in parts]) if parts else np.empty(0, dtype=int)
    issuance = np.concatenate([p[2] for p in parts]) if parts else np.empty(0)
    if len(y) < MIN_EXAMPLES or y.sum() < MIN_POSITIVE or y.sum() == len(y):
        return (f"Sin modelo: hay {len(y)} facturas con resultado conocido y {int(y.sum())} terminaron con más de "
                f"{LABEL_DAYS} días de vencidas; se necesitan al menos {MIN_EXAMPLES} y {MIN_POSITIVE}.")

    auc = None
    limit = issuance.max() - VALIDATION_DAYS
    trains, valid = issuance <= limit, issuance > limit
    if len(set(y[trains])) == 2 and len(set(y[valid])) == 2:
        model = _model().fit(x[trains], y[trains])
        auc = float(roc_auc_score(y[valid], model.predict_proba(x[valid])[:, 1]))

    model = _model().fit(x, y)
    at_cutoff = {c: variables(h, np.array([day], dtype=float))[0] for c, h in histories.items()}
    probabilities = model.predict_proba(np.vstack(list(at_cutoff.values())))[:, 1]
    return Evaluation(model=model, probabilities=dict(zip(at_cutoff, map(float, probabilities))),
                      variables=at_cutoff, auc_validation=auc, examples=len(y), positive=int(y.sum()))


def contributions(evaluation: Evaluation, customer_id: str) -> list[float]:
    """Contribution of each feature to the customer's risk versus an average customer (log-odds; positive raises it)."""
    scale, regression = evaluation.model[0], evaluation.model[-1]
    z = (evaluation.variables[customer_id] - scale.mean_) / scale.scale_
    return list(regression.coef_[0] * z)


def risk_queries(evaluation: Evaluation | str, customer_id: str, cutoff: date,
                     start: float) -> list[RecordedQuery]:
    parameters: dict[str, Any] = {"customer_id": customer_id, "cutoff": cutoff, "variables": VERSION_VARIABLES}
    fingerprint = INVOICES_HISTORY + VERSION_VARIABLES
    if isinstance(evaluation, str) or customer_id not in evaluation.probabilities:
        reason = evaluation if isinstance(evaluation, str) else "Sin modelo: el cliente no tiene facturas en el último año."
        return [recorded("ml_arrears_risk", fingerprint, parameters, ["customer_id", "model", "reason"],
                           [[customer_id, "without_model", reason]], start)]

    probabilities = evaluation.probabilities
    rank = 1 + sum(p > probabilities[customer_id] for p in probabilities.values())
    auc = round(evaluation.auc_validation, 2) if evaluation.auc_validation is not None else None
    risk = recorded(
        "ml_arrears_risk", fingerprint, parameters,
        ["customer_id", "model", "arrears_probability_pct", "risk_rank", "evaluated_customers",
         "auc_validation", "training_invoices", "invoices_with_arrears", "label"],
        [[customer_id, "logistic_regression", round(100 * probabilities[customer_id], 1), rank, len(probabilities),
          auc, evaluation.examples, evaluation.positive,
          f"Próxima factura con más de {LABEL_DAYS} días de vencida"]], start)
    values = evaluation.variables[customer_id]
    rows = sorted(
        ([name, round(float(value), 1), round(float(contribution), 2)]
         for name, value, contribution in zip(FACTORS, values, contributions(evaluation, customer_id))),
        key=lambda row: -abs(row[2]))
    factors = recorded("ml_risk_factors", fingerprint, parameters, ["factor", "customer_value", "contribution_at_risk"],
                          rows, start)
    return [risk, factors]


def arrears_risk(connection: psycopg.Connection, customer_id: str, cutoff: date) -> list[RecordedQuery]:
    start = time.perf_counter()
    rows = connection.execute(INVOICES_HISTORY, {"cutoff": cutoff, "window": WINDOW_DAYS}).fetchall()
    return risk_queries(evaluate(group(rows), cutoff), customer_id, cutoff, start)

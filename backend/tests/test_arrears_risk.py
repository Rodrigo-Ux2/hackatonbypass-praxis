import random
import time
from datetime import date, timedelta

import numpy as np

from agents.arrears_risk import History, group, risk_queries, evaluate, variables

CUTOFF = date(2026, 9, 30)


def _rows(seed: int = 1) -> list[tuple]:
    """One year of invoices: 40 stable customers (some chronically late) and C9999, which deteriorates since June."""
    chance = random.Random(seed)
    rows = []
    for i in range(41):
        customer = "C9999" if i == 40 else f"C{i:04d}"
        base_delay = 20 if i % 8 == 0 else chance.uniform(-3, 5)
        issuance = CUTOFF - timedelta(days=360)
        while issuance <= CUTOFF:
            delay = base_delay + chance.gauss(0, 3)
            if customer == "C9999" and issuance >= date(2026, 6, 1):
                delay = 35 + chance.gauss(0, 3)
            due_date = issuance + timedelta(days=30)
            payment = due_date + timedelta(days=round(delay))
            rows.append((customer, 30, 50_000_000, issuance, due_date, 1_000_000.0, payment if payment <= CUTOFF else None))
            issuance += timedelta(days=5)
    return rows


def test_variables_only_use_what_was_known_that_day():
    # Invoice issued on day 0, due on day 30 and paid on day 50: on day 40 it is still open and 10 days overdue.
    h = History(term=30, credit_limit=1_000_000, issuance=np.array([0.0]), due_date=np.array([30.0]),
                  payment=np.array([50.0]), value=np.array([500_000.0]))
    before, after = variables(h, np.array([40.0, 60.0]))
    assert before[0] == 0  # the payment of day 50 does not exist yet
    assert before[3] == 50 and before[5] == 10  # 50% of the limit overdue; 10 days overdue
    assert after[0] == 20 and after[4] == 0  # paid 20 days late; nothing open


def test_the_deteriorating_customer_comes_first():
    evaluation = evaluate(group(_rows()), CUTOFF)
    assert not isinstance(evaluation, str)
    probabilities = evaluation.probabilities
    assert max(probabilities, key=probabilities.get) == "C9999"
    assert probabilities["C9999"] > 0.5
    assert evaluation.auc_validation is not None and evaluation.auc_validation > 0.8


def test_citable_queries_with_probability_rank_and_factors():
    risk, factors = risk_queries(evaluate(group(_rows()), CUTOFF), "C9999", CUTOFF, time.perf_counter())
    row = dict(zip(risk.columns, risk.rows[0]))
    assert risk.name == "ml_arrears_risk" and row["risk_rank"] == 1 and row["evaluated_customers"] == 41
    assert 50 < row["arrears_probability_pct"] <= 100
    contributions = [abs(f[2]) for f in factors.rows]
    assert factors.name == "ml_risk_factors" and contributions == sorted(contributions, reverse=True)


def test_without_enough_data_there_is_no_model_and_it_says_so():
    few = [f for f in _rows() if f[0] in ("C0001", "C0002")]
    evaluation = evaluate(group(few), CUTOFF)
    assert isinstance(evaluation, str) and evaluation.startswith("Sin modelo")
    (risk,) = risk_queries(evaluation, "C0001", CUTOFF, time.perf_counter())
    assert risk.columns == ["customer_id", "model", "reason"] and risk.rows[0][1] == "without_model"

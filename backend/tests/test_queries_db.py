import os
from datetime import date

import psycopg
import pytest

from agents.queries import connect, arrears_queries
from agents.arrears_risk import arrears_risk
from data.customers import load_postgres

URL = os.environ.get("DATABASE_URL")


def _available() -> bool:
    if not URL:
        return False
    try:
        with psycopg.connect(URL, connect_timeout=3):
            return True
    except psycopg.Error:
        return False


pytestmark = [pytest.mark.db, pytest.mark.skipif(not _available(), reason="Postgres con el kit no disponible")]


def _by_name(queries):
    return {c.name: [dict(zip(c.columns, f)) for f in c.rows] for c in queries}


def test_arrears_c0496_at_close_match_verified():
    with connect(URL) as connection:
        data = _by_name(arrears_queries(connection, "C0496", date(2026, 9, 30)))
    exposure = data["customer_exposure"][0]
    assert exposure["max_overdue_days"] == 34
    assert exposure["pct_total_overdue"] == 14.1
    assert exposure["overdue_balance_cop"] == 48_647_744
    assert exposure["open_balance_cop"] == 89_461_493
    assert exposure["credit_limit_cop"] == 79_000_000
    trend = {f["month"]: f["avg_payment_days"] for f in data["payment_days_trend"]}
    assert trend["2025-10"] == 29.9 and trend["2026-07"] == 65.9
    assert {f["bucket"]: f["balance_cop"] for f in data["receivables_aging"]}["31_60"] == 13_929_947


def test_earlier_cutoff_does_not_see_later_payments():
    with connect(URL) as connection:
        data = _by_name(arrears_queries(connection, "C0496", date(2026, 6, 30)))
    assert max(f["month"] for f in data["payment_days_trend"]) <= "2026-06"


def test_recorded_query_carries_fingerprint_and_params():
    with connect(URL) as connection:
        query = arrears_queries(connection, "C0496", date(2026, 9, 30))[0]
    assert len(query.sql_hash) == 16
    assert query.parameters == {"customer_id": "C0496", "cutoff": "2026-09-30"}
    assert query.cutoff_date == date(2026, 9, 30)


def test_risk_model_ranks_c0496_first_at_close():
    with connect(URL) as connection:
        data = _by_name(arrears_risk(connection, "C0496", date(2026, 9, 30)))
    risk = data["ml_arrears_risk"][0]
    assert risk["risk_rank"] == 1 and risk["auc_validation"] > 0.8
    assert len(data["ml_risk_factors"]) == 7


def test_churn_dimensions_from_read_only_views():
    s = load_postgres(URL, date(2026,9,30))
    assert all(p.get('channel') for p in s.orders)
    assert all(r.get('supplier_id') and r.get('channel') and r.get('salesperson_id') for r in s.lines)
    assert s.query('churn_signals','C0061').cutoff_date == s.cutoff
    assert s.query('churn_cohorts','C0061').name == 'churn_cohorts'

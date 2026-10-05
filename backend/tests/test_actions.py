from datetime import date, datetime, timezone

import pytest

from agents.actions import arrears_alternatives, arrears_bucket
from contracts.query import RecordedQuery


def _query(name: str, columns: list[str], rows: list[list]) -> RecordedQuery:
    return RecordedQuery(query_id=f"Q-{name}", name=name, parameters={}, cutoff_date=date(2026, 9, 30),
                              columns=columns, rows=rows, sql_hash="0" * 16, executed_at=datetime.now(timezone.utc))


def _queries(max_days: int, balances: dict[str, int], open: int, credit_limit: int) -> dict[str, RecordedQuery]:
    exposure = _query("customer_exposure",
                           ["customer_id", "credit_limit_cop", "open_balance_cop", "max_overdue_days"],
                           [["C0496", credit_limit, open, max_days]])
    aging = _query("receivables_aging", ["bucket", "invoices", "balance_cop"],
                           [[t, 1, s] for t, s in balances.items()])
    return {c.query_id: c for c in (exposure, aging)}


@pytest.mark.parametrize("days,bucket", [(None, None), (0, None), (1, "1_15"), (15, "1_15"), (16, "16_30"),
                                         (30, "16_30"), (31, "31_60"), (60, "31_60"), (61, "over_60")])
def test_policy_buckets(days, bucket):
    assert arrears_bucket(days) == bucket


def test_c0496_at_close():
    queries = _queries(34, {"1_15": 16_751_386, "16_30": 17_966_411, "31_60": 13_929_947, "on_time": 40_813_749},
                           open=89_461_493, credit_limit=79_000_000)
    alternatives = arrears_alternatives(queries)
    assert [(a.action_id, a.expected_impact.amount_cop) for a in alternatives] == [
        ("cash_only_orders", 13_929_947), ("review_credit_limit", 10_461_493), ("payment_agreement_call", 17_966_411)]
    assert alternatives[0].owner == "Jefe de cartera"
    assert alternatives[0].parameters == {"customer_id": "C0496"}
    assert alternatives[0].expected_impact.query_ids == ["Q-receivables_aging"]


def test_low_bucket_does_not_escalate():
    alternatives = arrears_alternatives(_queries(10, {"1_15": 500_000}, open=500_000, credit_limit=1_000_000))
    assert [a.action_id for a in alternatives] == ["payment_reminder"]


def test_bucket_without_balance_is_omitted():
    alternatives = arrears_alternatives(_queries(20, {"16_30": 300_000}, open=300_000, credit_limit=1_000_000))
    assert [a.action_id for a in alternatives] == ["payment_agreement_call"]


def test_without_arrears_there_are_no_actions():
    assert arrears_alternatives(_queries(0, {"on_time": 900_000}, open=900_000, credit_limit=1_000_000)) == []

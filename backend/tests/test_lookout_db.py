import os
from datetime import date, timedelta

import psycopg
import pytest

from agents.queries import connect
from lookout.receivables import detect_receivables
from lookout.arrears import detect_arrears
from lookout.results import review_receivables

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


def _customers(cutoff: date) -> list[str]:
    with connect(URL) as connection:
        return [d.cause_key for d in detect_arrears(connection, cutoff)]


def test_at_close_only_detects_c0496_with_traceable_alert():
    with connect(URL) as connection:
        (detection,) = detect_arrears(connection, date(2026, 9, 30))
    alert = detection.assemble("A-0100")
    assert alert.cause_key == "customer:C0496" and alert.severity == "critical"
    assert alert.impact.amount_cop == 48_647_744
    references = {m.query_id for m in alert.metrics} | set(alert.impact.query_ids)
    assert references <= {c.query_id for c in detection.queries}


def test_before_visible_deterioration_detects_nothing():
    assert _customers(date(2026, 6, 30)) == []


def test_weekly_sweep_without_false_positives():
    cutoff, marked = date(2025, 12, 1), {}
    while cutoff <= date(2026, 9, 30):
        for key in _customers(cutoff):
            marked.setdefault(key, cutoff)
        cutoff += timedelta(days=7)
    assert list(marked) == ["customer:C0496"]
    assert marked["customer:C0496"] <= date(2026, 7, 20)


def test_c0496_pays_overdue_but_keeps_slipping_and_stays_unresolved():
    with connect(URL) as connection:
        (detection,) = detect_arrears(connection, date(2026, 7, 9))
        alert = detection.assemble("A-0100")
        reviews = {h: review_receivables(connection, alert, date(2026, 7, 9), h)[0] for h in (7, 30, 60)}
    assert reviews[7].result == "in_progress" and reviews[7].label == "no pagó"
    paid = reviews[30]
    assert paid.label == "pagó" and paid.active_problem and paid.result == "in_progress"
    assert {m.name: m.value for m in paid.metrics}["recovered_amount"] == 24_468_467
    assert reviews[60].result == "unresolved"


def _by_type(cutoff: date) -> dict[str, list]:
    with connect(URL) as connection:
        detections = detect_receivables(connection, cutoff)
    grouped: dict[str, list] = {}
    for d in detections:
        grouped.setdefault(d.type, []).append(d)
    return grouped


def test_receivables_at_close_match_verified_c0496():
    detections = _by_type(date(2026, 9, 30))
    (concentration,) = detections["receivables_concentration"]
    row = dict(zip(concentration.queries[0].columns, concentration.queries[0].rows[0]))
    assert concentration.cause_key == "customer:C0496" and concentration.merge is not None
    assert (row["pct_total_overdue"], row["overdue_balance_cop"], row["max_overdue_days"]) == (14.1, 48_647_744, 34)


def test_buckets_and_over_limit_only_with_more_than_15_days_overdue():
    detections = _by_type(date(2026, 7, 9))
    assert "receivables_concentration" not in detections  # C0496 crosses 10% on 2026-07-20
    for d in detections["overdue_receivables"] + detections["over_credit_limit"]:
        alert = d.assemble("A-0100")
        assert {m.name: m.value for m in alert.metrics}["max_overdue_days"] > 15
        escalated = d.cause_key.endswith(":escalado")
        assert alert.inbox == ("inbox" if escalated else "digest")
        assert d.suppressed_by == ("growing_arrears", d.cause_key.split(":bucket")[0])
    assert all(d.assemble("A-0100").impact.amount_cop > 0 for d in detections["over_credit_limit"])


def test_follow_up_of_a_digest_case():
    with connect(URL) as connection:
        detection = next(d for d in detect_receivables(connection, date(2026, 7, 9)) if d.type == "overdue_receivables")
        follow_up, queries = review_receivables(connection, detection.assemble("A-0100"), date(2026, 7, 9), 60)
    assert follow_up.result in ("resolved", "unresolved")
    assert {m.query_id for m in follow_up.metrics} <= {c.query_id for c in queries}


def test_concentration_requires_material_overdue():
    # 2025-11-01: the total overdue receivables are small and customers with less than a million overdue exceeded 10%.
    assert "receivables_concentration" not in _by_type(date(2025, 11, 1))
    (concentration,) = _by_type(date(2025, 12, 11))["receivables_concentration"]
    assert concentration.cause_key == "customer:C0416" and concentration.assemble("A-0100").impact.amount_cop >= 5_000_000


def test_over_60_days_material_escalates_to_the_inbox():
    detections = _by_type(date(2026, 2, 21))["overdue_receivables"]
    alerts = {d.cause_key: d.assemble("A-0100") for d in detections}
    escalated = alerts["customer:C0406:bucket:over_60:escalado"]
    assert escalated.inbox == "inbox" and escalated.severity == "high" and escalated.impact.amount_cop == 22_920_580
    small = [a for c, a in alerts.items() if c.endswith(":bucket:over_60")]
    assert small and all(a.inbox == "digest" and a.impact.amount_cop < 5_000_000 for a in small)


def test_receivables_control_matches_the_lookout_and_links_dossiers():
    from lookout.receivables import receivables_control
    with connect(URL) as connection:
        control = receivables_control(connection, date(2026, 9, 30), {"C0496": ["A-0001"]})
    overdue = sum(t.balance_cop for t in control.buckets if t.bucket != "on_time")
    assert control.total_overdue_cop == overdue
    c0496 = next(c for c in control.customers if c.customer_id == "C0496")
    assert c0496.trend and c0496.alert_ids == ["A-0001"] and c0496.bucket == "31_60"
    assert (c0496.overdue_balance_cop, c0496.pct_total_overdue) == (48_647_744, 14.1)
    assert control.trend_customers == 1 and control.customers_over_concentration == 1  # same as the Lookout at close
    assert [c.overdue_balance_cop for c in control.customers] == sorted((c.overdue_balance_cop for c in control.customers), reverse=True)

from datetime import date, datetime, timezone

from agents.verifier import figures, global_allowed, verify_analysis, verify_texts
from contracts.query import RecordedQuery


def _query(query_id, columns, rows):
    return RecordedQuery(query_id=query_id, name="test", parameters={"cutoff": "2026-09-30"},
                              cutoff_date=date(2026, 9, 30), columns=columns, rows=rows,
                              sql_hash="0" * 16, executed_at=datetime.now(timezone.utc))


TREND = _query("Q-1", ["month", "avg_payment_days"], [["2025-12", 29.8], ["2026-07", 65.9]])
EXPOSURE = _query("Q-2", ["overdue_balance_cop", "pct_total_overdue"], [[48647744, 14.1]])
QUERIES = {"Q-1": TREND, "Q-2": EXPOSURE}
POLICY = ["31 a 60 días vencido, pedidos nuevos solo de contado. Más de 50% frente a su histórico."]


def _analysis(**changes):
    base = {
        "what_happened": "Desde 2026 los días de pago subieron hasta 65,9 días.",
        "cause": {"text": "Deterioro sostenido: de 29,8 a 65,9 días.", "confidence": "high", "query_ids": ["Q-1"]},
        "claims": [{"text": "Su vencido es el 14,1% del total.", "values": [14.1], "query_id": "Q-2"}],
        "risks_and_assumptions": ["Supera el 50% de aumento que fija la política."],
    }
    base.update(changes)
    return base


def test_reads_figures_in_colombian_format():
    text = "Pasó de 29,8 a 65,9 días y debe $ 48.647.744 (14,1%)."
    assert [v for _, v, _, _ in figures(text)] == [29.8, 65.9, 48647744.0, 14.1]


def test_ignores_entity_codes():
    assert figures("C0496 compra en P0119@BOD-MDE") == []


def test_millions_and_rounding_to_integer():
    allowed = global_allowed(QUERIES, [])
    assert verify_texts(["Debe 48,6 millones y paga a 66 días."], allowed) == (2, [])


def test_invented_figure_does_not_pass():
    allowed = global_allowed(QUERIES, POLICY)
    total, failures = verify_texts(["Paga un 121% más tarde."], allowed)
    assert total == 0 and failures == ["121%"]


def test_decimal_with_point_does_not_pass():
    total, failures = verify_texts(["Paga a 65.9 días."], global_allowed(QUERIES, []))
    assert failures  # forces the use of a decimal comma and a retry


def test_valid_analysis_passes_with_figures_from_queries_and_policy():
    total, failures = verify_analysis(_analysis(), QUERIES, POLICY)
    assert failures == [] and total >= 5


def test_finding_with_figure_from_another_query_fails():
    bad = _analysis(claims=[{"text": "Paga a 65,9 días.", "values": [65.9], "query_id": "Q-2"}])
    _, failures = verify_analysis(bad, QUERIES, POLICY)
    assert any("Q-2" in f for f in failures)


def test_missing_citation_fails():
    bad = _analysis(claims=[{"text": "Algo.", "values": [], "query_id": "Q-9"}])
    _, failures = verify_analysis(bad, QUERIES, POLICY)
    assert any("Q-9" in f for f in failures)


def test_without_findings_or_cause_without_queries_fails():
    _, failures = verify_analysis(_analysis(claims=[]), QUERIES, POLICY)
    assert any("hallazgo" in f for f in failures)
    without_citations = _analysis(cause={"text": "Sin datos.", "confidence": "low", "query_ids": []})
    _, failures = verify_analysis(without_citations, QUERIES, POLICY)
    assert any("causa" in f for f in failures)

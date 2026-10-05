"""Discount control: passes or fails per COM-POL-002, alert to the manager and benefit only as context."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from agents.actions import rows, by_name
from agents.discounts import discounts_alternatives
from agents.research import CustomerEvidence
from agents.orchestrator import Orchestrator
from contracts.alert import AlertStatus
from contracts.package import HumanDecision
from data.customers import Snapshot
from data.discounts import weekly_control, salesperson_evidence, rules, closed_week
from core.app import store
from tests.fakes import FakeClaude, decider_ok
from lookout import discounts as lookout

CUTOFF = date(2026, 9, 30)              # Wednesday: the last closed week is the one from the 21st to the 27th
WEEK = date(2026, 9, 21)
MANAGEMENT = {"user": "gerencia.comercial", "role": "management"}
CITY = {"V01": "Barranquilla", "V02": "Cartagena", "V03": "Barranquilla", "V04": "Cartagena",
          "V05": "Barranquilla", "V06": "Cali"}


class Data:
    """Single-line orders; each salesperson has their own retail customer (10% cap, special 13%)."""

    def __init__(self):
        self.orders, self.lines, self.n = [], [], 0

    def line(self, day, salesperson, discount=5.0, approval="N", price=100.0, cost=60.0, quantity=10, sku="P1"):
        self.n += 1
        order = {"order_id": f"PED-{self.n}", "date": day.isoformat(), "customer_id": f"C-{salesperson}",
                  "salesperson_id": salesperson, "city": CITY[salesperson], "status": "Facturado", "channel": "Televenta"}
        self.orders.append(order)
        self.lines.append({**order, "sku": sku, "line": "Hogar", "abc_class": "A", "supplier_id": "PR1",
                            "quantity": quantity, "list_price": 100.0, "unit_price": price,
                            "discount_pct": discount, "special_approval": approval,
                            "net_value": round(quantity*price*(1-discount/100)), "unit_cost": cost})

    def weeks(self, since, until, salesperson, **kw):
        monday = since
        while monday <= until:
            self.line(monday+timedelta(days=1), salesperson, **kw)
            monday += timedelta(days=7)

    def snapshot(self, cutoff=CUTOFF):
        customers = [{"customer_id": f"C-{v}", "segment": "Minoristas", "salesperson_id": v, "city": c,
                     "signup_date": "2025-01-01", "term_days": 30, "credit_limit": 1000000} for v, c in CITY.items()]
        prices = [{"sku": s, "effective_date": "2025-10-01", "list_price": 100.0} for s in ("P1", "P2")]
        return Snapshot(cutoff, self.orders, self.lines, customers, prices=prices)


@pytest.fixture
def data():
    d = Data()
    for v in CITY:
        d.weeks(date(2026, 6, 1), WEEK, v)        # history in policy for everyone
    return d


def row(control, salesperson):
    return next(v for v in control["salespeople"] if v["salesperson_id"] == salesperson)


def test_rules_and_weeks_come_from_the_policy():
    r = rules(CUTOFF)
    assert r.caps["Minoristas"] == (10, 13) and r.mark == "S" and r.consecutive_weeks == 2
    assert rules(date(2025, 12, 31)) is None
    assert closed_week(CUTOFF) == (WEEK, date(2026, 9, 27))
    assert closed_week(date(2026, 9, 27)) == (WEEK, date(2026, 9, 27))
    assert closed_week(date(2026, 9, 28)) == (WEEK, date(2026, 9, 27))


def test_each_policy_rule_decides_pass_or_fail(data):
    day = WEEK+timedelta(days=2)
    data.line(day, "V01", discount=10)                      # at the cap
    data.line(day, "V01", discount=12, approval="S")      # with approval, under the special cap
    data.line(day, "V02", discount=12)                      # over the cap without the flag
    data.line(day, "V03", discount=14, approval="S")      # over the special cap even with the flag
    data.line(day, "V04", discount=0, price=80)            # price off the list: 20% effective
    data.line(day, "V05", discount=5, cost=98)             # below cost with an allowed discount
    data.line(day, "V06", discount=12, cost=95)            # outside policy and below cost
    c = weekly_control(data.snapshot())
    assert row(c, "V01")["result"] == "PASA"
    assert row(c, "V02")["lines_over_cap_without_approval"] == 1 and row(c, "V02")["approvable_lines"] == 1
    assert row(c, "V03")["lines_over_special_cap"] == 1 and row(c, "V03")["approvable_lines"] == 0
    v4 = row(c, "V04")
    assert v4["result"] == "NO PASA" and v4["price_lines_outside_list"] == 1 and v4["max_discount_pct"] == 20
    assert v4["discount_excess_cop"] == 100       # 10 u x list 100 x (20% - 10%)
    v5 = row(c, "V05")
    assert v5["result"] == "PASA" and v5["lines_below_cost_within_cap"] == 1
    v6 = row(c, "V06")
    assert v6["result"] == "NO PASA" and v6["lines_below_cost"] == 1 and v6["loss_below_cost_cop"] == 70


def test_two_consecutive_weeks_remove_the_authority_to_quote(data):
    data.line(WEEK-timedelta(days=13), "V02", discount=12)   # week of the 7th: fails
    data.line(WEEK-timedelta(days=5), "V03", discount=12)    # week of the 14th: fails
    data.line(WEEK+timedelta(days=1), "V02", discount=12)    # week of the 21st: fails after one that passes
    data.line(WEEK+timedelta(days=1), "V03", discount=12)    # week of the 21st: second in a row
    c = weekly_control(data.snapshot())
    assert row(c, "V02")["consecutive_weeks_not_passing"] == 1 and not row(c, "V02")["loses_quote_authority"]
    assert row(c, "V03")["consecutive_weeks_not_passing"] == 2 and row(c, "V03")["loses_quote_authority"]


def test_anything_after_cutoff_is_excluded(data):
    data.line(date(2026, 9, 29), "V02", discount=25)
    assert row(weekly_control(data.snapshot(date(2026, 9, 28))), "V02")["result"] == "PASA"
    with pytest.raises(ValueError):
        weekly_control(data.snapshot(date(2026, 9, 28)), date(2026, 10, 4))


def test_detector_one_alert_per_salesperson_and_week(data):
    data.line(WEEK-timedelta(days=5), "V02", discount=12)
    data.line(WEEK+timedelta(days=1), "V02", discount=12, cost=95)
    s = data.snapshot()
    new = lookout.sweep(store, s)
    assert len(new) == 1 and lookout.sweep(store, s) == []
    a = store.alerts[new[0]]
    assert a.type == "discount_outside_policy" and a.entity.entity_id == "V02" and a.inbox == "inbox"
    assert a.severity == "high" and "2 semanas seguidas" in a.title
    assert all(q in store.queries for q in a.evidence_refs)
    review = [e for e in store.event_log if e.type == "weekly_discounts_control"][-1]
    assert review.data["not_pass"] == ["V02"] and review.data["end_week"] == "2026-09-27"
    store.restart(None)
    assert lookout.sweep(store, s) == new                     # a restart reviews again


def test_mandatory_measures_are_in_all_alternatives(data):
    data.line(WEEK-timedelta(days=5), "V02", discount=12)
    data.line(WEEK+timedelta(days=1), "V02", discount=12)
    data.line(WEEK+timedelta(days=1), "V02", discount=12, cost=95)
    queries = {q.query_id: q for q in salesperson_evidence(data.snapshot(), "V02", date(2026, 9, 27))}
    alternatives = discounts_alternatives(queries)
    assert [a.action_id for a in alternatives] == ["apply_discounts_policy", "apply_policy_and_route_approvals"]
    for a in alternatives:
        texts = " ".join(p.description for p in a.steps)
        assert "facultad de cotizar sin revisión previa" in texts and "Gerencia General" in texts
        assert a.allowed_roles == ["management"] and a.parameters["salesperson_id"] == "V02"
        assert "Prohibic" in a.allowed_by or "bajo costo" in a.allowed_by


def test_same_off_list_price_across_salespeople_is_flagged_without_exempting(data):
    for v in ("V01", "V02"):
        data.line(WEEK+timedelta(days=1), v, discount=0, price=62, sku="P2")
    queries = {q.query_id: q for q in salesperson_evidence(data.snapshot(), "V01", date(2026, 9, 27))}
    pattern = rows(by_name(queries, "price_common_pattern"))
    assert pattern[0]["salespeople"] == "V01, V02" and pattern[0]["effective_discount_pct"] == 38
    assert rows(by_name(queries, "week_discounts_control"))[0]["result"] == "NO PASA"
    steps = " ".join(p.description for p in discounts_alternatives(queries)[0].steps)
    assert "mal cargado" in steps and "Notificar a V01" in steps


def test_benefit_compares_with_regional_peers(data):
    for v in ("V01", "V02"):                                       # base: same sale
        data.weeks(date(2026, 7, 27), date(2026, 8, 17), v)
    data.weeks(date(2026, 8, 31), WEEK, "V02", discount=20, quantity=30)
    data.weeks(date(2026, 8, 31), WEEK, "V01", quantity=10)
    queries = {q.query_id: q for q in salesperson_evidence(data.snapshot(), "V02", date(2026, 9, 27))}
    b = rows(by_name(queries, "salesperson_benefit"))[0]
    assert b["weeks_comparadas"] == 4 and b["region_pairs_salespeople"] == 4
    assert b["sales_variation_pct"] > b["region_pairs_sales_variation_pct"]
    assert b["sales_outside_policy_cop"] == 4*2400 and b["lines_margin_outside_policy_pct"] == 25
    assert b["sales_difference_vs_pairs_pp"] == round(b["sales_variation_pct"]-b["region_pairs_sales_variation_pct"], 1)


def _analysis(queries, classification="apparent_benefit", figure=None):
    control = by_name(queries, "week_discounts_control"); c = rows(control)[0]
    benefit = by_name(queries, "salesperson_benefit")
    n = c["lines_outside_policy"] if figure is None else figure
    return {"what_happened": f"{c['salesperson_id']} dio {n} descuentos sobre el tope sin aprobación.",
            "cause": {"text": "Descuentos por encima del tope del segmento.", "confidence": "high",
                      "query_ids": [control.query_id]},
            "claims": [{"text": f"Tuvo {c['lines_outside_policy']} líneas fuera de política.",
                              "values": [c["lines_outside_policy"]], "query_id": control.query_id,
                              "references": [{"column": "lines_outside_policy", "row": 0,
                                "value": c["lines_outside_policy"], "unit": "quantity",
                                "entity": c["salesperson_id"], "cutoff_date": str(control.cutoff_date)}]}],
            "risks_and_assumptions": ["La comparación con pares no prueba causalidad."],
            "benefit_evaluation": {"classification": classification, "query_ids": [benefit.query_id],
                                     "justification": f"Sus ventas crecieron más que las de sus pares en {n} líneas."}}


def _orchestrate(data, analysis_script):
    data.line(WEEK-timedelta(days=5), "V02", discount=12)
    data.line(WEEK+timedelta(days=1), "V02", discount=12)
    s = data.snapshot()
    [ident] = lookout.sweep(store, s)
    queries = {q: store.queries[q] for q in store.alerts[ident].evidence_refs}
    claude = FakeClaude({"LlmDiscountAnalysis": [f(queries) for f in analysis_script],
        "StrategistDrafting": [{"recommended_action": "apply_discounts_policy",
                                "summary": "V02 no pasó el control; se aplican las medidas de la política.",
                                "risks": ["La relación con el vendedor puede resentirse."]}],
        "DeciderResponse": [decider_ok("apply_discounts_policy")]})
    orchestrator = Orchestrator(claude, store, CustomerEvidence(lambda cutoff: s))
    store.change_status(ident, AlertStatus.in_analysis, "test")
    orchestrator.analyze(ident)
    return ident, orchestrator, claude


def test_claude_evaluates_benefit_but_does_not_change_measures(data):
    ident, orchestrator, claude = _orchestrate(data, [_analysis])
    package = store.packages[ident]
    assert store.alerts[ident].status == AlertStatus.proposal
    assert package.benefit_evaluation.classification == "apparent_benefit"
    assert package.benefit_evaluation.modifies_result is False
    assert "COM-POL-002" in claude.calls[0]["messages"][0]["content"]
    for a in package.alternatives:
        assert any("facultad de cotizar sin revisión previa" in p.description for p in a.steps)
    decision = HumanDecision(decision="approve", action_id="apply_discounts_policy", package_version=1, **MANAGEMENT)
    store.decide(ident, decision)
    orchestrator.resume(ident, decision)
    artifacts = store.sandbox[f"{ident}:apply_discounts_policy:v1"]["artifacts"]
    assert "commercial_condition" in {a["type"] for a in artifacts}
    assert store.alerts[ident].status == AlertStatus.executed


def test_invented_figure_in_justification_forces_retry(data):
    ident, _, claude = _orchestrate(data, [lambda q: _analysis(q, figure=987), _analysis])
    assert [x["schema"] for x in claude.calls].count("LlmDiscountAnalysis") == 2
    assert store.packages[ident].benefit_evaluation is not None


def test_other_role_neither_approves_nor_changes_the_salesperson(data):
    ident, orchestrator, _ = _orchestrate(data, [_analysis])
    from agents.executor import ActionNotAllowed
    with pytest.raises(ActionNotAllowed):
        orchestrator.validate_decision(ident, HumanDecision(decision="approve", action_id="apply_discounts_policy",
                                                            user="sales", role="commercial"))
    with pytest.raises(ActionNotAllowed):
        orchestrator.validate_decision(ident, HumanDecision(decision="edit", action_id="apply_discounts_policy",
            parameters={"salesperson_id": "V01", "note": "", "term_days": 2}, **MANAGEMENT))


def test_api_weekly_control(monkeypatch, data):
    from core import app as api
    data.line(WEEK+timedelta(days=1), "V02", discount=12)
    s = data.snapshot()
    monkeypatch.setattr(api, "source", lambda cutoff: s)
    store.simulated_date = CUTOFF
    customer = TestClient(api.app)
    r = customer.get("/discounts/control")
    assert r.status_code == 200
    body = r.json()
    assert body["end_week"] == "2026-09-27" and body["not_pass"] == 1 and body["pass_"] == 5
    assert next(v for v in body["salespeople"] if v["salesperson_id"] == "V02")["alert_id"] is None
    assert customer.post("/simulation/evaluate").status_code == 200
    r = customer.get("/discounts/control")
    assert next(v for v in r.json()["salespeople"] if v["salesperson_id"] == "V02")["alert_id"] in store.alerts
    assert customer.get("/discounts/control", params={"end_week": "2026-10-04"}).status_code == 409
    assert customer.get("/discounts/control", params={"end_week": "2025-12-28"}).status_code == 422

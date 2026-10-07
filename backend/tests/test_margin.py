"""Margin control: causes by policy (OPE-POL-007, COM-POL-002), line drop as a symptom and bounded proposals."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from agents.actions import rows, by_name
from agents.executor import ActionNotAllowed, validate
from agents.research import CustomerEvidence
from agents.margin import margin_alternatives, evidence as margin_evidence
from agents.orchestrator import Orchestrator
from agents.verifier import verify_analysis
from knowledge.catalog import PolicyChunk
from contracts.alert import AlertStatus
from contracts.package import HumanDecision
from data import margin as m
from data.calendar import business_days_between, holidays, sum_business_days
from data.customers import Snapshot
from core.app import store
from tests.fakes import FakeClaude, decider_ok
from lookout import discounts as discounts_lookout
from lookout import margin as lookout

RISE = date(2026, 8, 15)                # Saturday; Monday the 17th is a holiday
MANAGEMENT = {"user": "gerencia.comercial", "role": "management"}
SKUS = {"H1": ("Hogar", "PRX"), "H2": ("Hogar", "PRX"), "H3": ("Hogar", "PRY"),
        "A1": ("Aseo", "PRZ"), "A2": ("Aseo", "PRZ"), "F1": ("Alimentos", "PRW")}
CUSTOMERS = {"C-MIN": "Minoristas", "C-GS": "Grandes superficies"}


class Data:
    """One daily line per SKU with list 100, cost 60 and a 5% discount to a retailer (10% cap)."""

    def __init__(self, since=date(2026, 5, 1), until=date(2026, 9, 30)):
        self.orders, self.lines, self.n = [], [], 0
        self.prices = [{"sku": s, "effective_date": "2025-10-01", "list_price": 100.0} for s in SKUS]
        self.costs = [{"sku": s, "supplier_id": SKUS[s][1], "effective_date": "2025-10-01",
                        "unit_cost": 88.0 if s == "F1" else 60.0} for s in SKUS]
        day = since
        while day <= until:
            for sku in ("H1", "H2", "H3", "A1", "F1"):
                self.line(day, sku)
            day += timedelta(days=1)

    def cost(self, sku, day):
        effective = [c for c in self.costs if c["sku"] == sku and date.fromisoformat(c["effective_date"]) <= day]
        return max(effective, key=lambda c: c["effective_date"])["unit_cost"]

    def list_price(self, sku, day):
        effective = [p for p in self.prices if p["sku"] == sku and date.fromisoformat(p["effective_date"]) <= day]
        return max(effective, key=lambda p: p["effective_date"])["list_price"]

    def line(self, day, sku, salesperson="V01", customer="C-MIN", discount=5.0, price=None, quantity=10):
        self.n += 1
        order = {"order_id": f"PED-{self.n}", "date": day.isoformat(), "customer_id": customer, "salesperson_id": salesperson,
                  "city": "Cali", "status": "Facturado", "channel": "Televenta"}
        list_price = self.list_price(sku, day)
        unit = list_price if price is None else price
        self.orders.append(order)
        self.lines.append({**order, "sku": sku, "line": SKUS[sku][0], "abc_class": "A", "supplier_id": SKUS[sku][1],
                            "quantity": quantity, "list_price": list_price, "unit_price": unit,
                            "discount_pct": discount, "special_approval": "N",
                            "net_value": round(quantity*unit*(1-discount/100)), "unit_cost": self.cost(sku, day)})

    def rise(self, skus, day, cost):
        for s in skus:
            self.costs.append({"sku": s, "supplier_id": SKUS[s][1], "effective_date": day.isoformat(), "unit_cost": cost})
        # Sales since the rise carry the new cost, as in the kit.
        for line in self.lines:
            if line["sku"] in skus and date.fromisoformat(line["date"]) >= day:
                line["unit_cost"] = self.cost(line["sku"], date.fromisoformat(line["date"]))

    def review_list(self, skus, day, price):
        for s in skus:
            self.prices.append({"sku": s, "effective_date": day.isoformat(), "list_price": price})
        for line in self.lines:
            if line["sku"] in skus and date.fromisoformat(line["date"]) >= day:
                line.update(list_price=price, unit_price=price,
                             net_value=round(line["quantity"]*price*(1-line["discount_pct"]/100)))

    def snapshot(self, cutoff):
        customers = [{"customer_id": c, "segment": s, "salesperson_id": "V01", "city": "Cali", "signup_date": "2025-01-01",
                     "term_days": 30, "credit_limit": 1000000} for c, s in CUSTOMERS.items()]
        return Snapshot(cutoff, self.orders, self.lines, customers, prices=self.prices, costs=self.costs)


@pytest.fixture
def data():
    return Data()


def sweep_until(data, since, until):
    new, day = [], since
    while day <= until:
        store.simulated_date = day
        new += lookout.sweep(store, data.snapshot(day))
        day += timedelta(days=1)
    return new


def in_inbox(new):
    return [store.alerts[i] for i in new if store.alerts[i].inbox == "inbox"]


def test_business_term_counts_colombian_holidays():
    assert date(2026, 8, 17) in holidays(2026) and date(2026, 1, 12) in holidays(2026)
    assert sum_business_days(RISE, 10) == date(2026, 8, 31)
    assert business_days_between(date(2026, 8, 28), date(2026, 8, 31)) == 1


def test_review_rule_comes_from_the_catalog_and_is_validated():
    r = m.rules(RISE)
    assert r.rise_threshold_pct == 5 and r.business_days_term == 10 and r.min_values["Hogar"] == 25
    assert m.rules(date(2025, 12, 31)) is None
    with pytest.raises(ValueError):
        PolicyChunk(id="OPE-POL-007-PRECIO-001", document="d", code="OPE-POL-007", version=3,
                          valid_from=date(2026, 1, 1), approved_by="GG", section="Revisión de precios", type="rule",
                          content="x", metadata={"cost_increase_pct_greater_than": 5, "business_days_review_term": "diez"},
                          source="Politica_Inventario_y_Precios.pdf", page=1)


def test_rise_over_threshold_creates_one_alert_per_supplier_and_date(data):
    data.rise(["H1", "H2"], RISE, 80.0)          # +33.3%
    data.rise(["H3"], RISE, 63.0)                # +5.0%: does not exceed the threshold
    assert m.rises(data.snapshot(RISE-timedelta(days=1))) == []   # anything after the cutoff does not enter
    new = sweep_until(data, RISE, RISE)
    [alert] = in_inbox(new)
    assert alert.type == "erosion_margin" and alert.entity.entity_type == "supplier" and alert.entity.entity_id == "PRX"
    assert alert.grouped_alerts == 2 and alert.severity == "high" and "vence el 31/08" in alert.title
    assert alert.impact.amount_cop == 2*20*300            # Δcost × 300 units per month per SKU
    assert all(q in store.queries for q in alert.evidence_refs)
    review = rows(by_name({q: store.queries[q] for q in alert.evidence_refs}, "supplier_price_review"))
    assert {f["sku"] for f in review} == {"H1", "H2"} and review[0]["deadline"] == "2026-08-31"
    assert lookout.sweep(store, data.snapshot(RISE)) == []                       # idempotent


def test_rise_before_the_policy_does_not_alert(data):
    data.rise(["H1"], date(2025, 11, 1), 80.0)
    assert m.rises(data.snapshot(date(2025, 11, 5))) == []


def test_overdue_term_raises_severity_and_review_closes(data):
    data.rise(["H1", "H2"], RISE, 80.0)
    [alert] = in_inbox(sweep_until(data, RISE, date(2026, 9, 1)))
    assert alert.severity == "critical" and "venció el 31/08" in alert.title
    assert [e for e in store.event_log if e.type == "overdue_review_term"]
    data.review_list(["H1", "H2"], date(2026, 9, 2), 120.0)
    sweep_until(data, date(2026, 9, 2), date(2026, 9, 2))
    assert alert.episode_status == "under_observation"
    assert [e for e in store.event_log if e.type == "recorded_price_review"]


def test_already_reviewed_rise_creates_no_alert_in_a_new_simulation(data):
    data.rise(["H1", "H2"], RISE, 80.0)
    data.review_list(["H1", "H2"], date(2026, 8, 20), 120.0)
    assert in_inbox(sweep_until(data, date(2026, 9, 1), date(2026, 9, 1))) == []


def test_line_drop_explained_by_rise_does_not_duplicate_the_alert(data):
    data.rise(["H1", "H2"], RISE, 80.0)
    new = sweep_until(data, RISE, date(2026, 8, 22))
    assert len(in_inbox(new)) == 1
    home = next(l for l in m.margin_control(data.snapshot(date(2026, 8, 22)))["lines"] if l["line"] == "Hogar")
    assert home["status"] == "drop" and home["explained_by_episode"] == m.rise_episode("PRX", RISE)
    [event] = [e for e in store.event_log if e.type == "explained_line_margin"]
    assert event.data["line"] == "Hogar" and event.alert_id == in_inbox(new)[0].alert_id


def test_bridge_sums_exactly_and_attributes_the_cost(data):
    data.rise(["H1", "H2"], RISE, 80.0)
    p = m.line_bridge(data.snapshot(date(2026, 8, 22)), "Hogar")
    components = sum(p[f"{c}_pp"] for c in m.COMPONENTS)
    assert abs(components-p["variation_pp"]) < 0.02 and p["cost_pp"] < -10 and abs(p["discount_pp"]) < 0.01
    assert set(p["by_sku"].sort_values("cost").index[:2]) == {"H1", "H2"}


def test_drop_without_detected_cause_creates_line_alert(data):
    for d in range(7):                            # discount within the cap of Large retailers (18%)
        data.line(date(2026, 9, 24)+timedelta(days=d), "A1", customer="C-GS", discount=17, quantity=60)
    new = sweep_until(data, date(2026, 9, 30), date(2026, 9, 30))
    [alert] = in_inbox(new)
    assert alert.entity.entity_type == "line" and alert.entity.entity_id == "Aseo"
    assert "sin una causa única" in alert.title
    p = m.line_bridge(data.snapshot(date(2026, 9, 30)), "Aseo")
    assert p["discount_pp"] < -3 and abs(p["discount_outside_policy_pp"]) < 0.01


def test_off_list_price_one_alert_per_sku_linked_to_discounts(data):
    for salesperson in ("V01", "V02"):
        for day in (date(2026, 9, 1), date(2026, 9, 2)):
            data.line(day, "A2", salesperson=salesperson, discount=0, price=50.0)
    cutoff = date(2026, 9, 7)
    store.simulated_date = cutoff
    s = data.snapshot(cutoff)
    discounts = discounts_lookout.sweep(store, s)
    new = lookout.sweep(store, s)
    price = [store.alerts[i] for i in new if store.alerts[i].type == "price_outside_list"]
    assert len(price) == 1
    alert = price[0]
    assert alert.entity.entity_id == "A2" and alert.severity == "high" and "4 bajo costo" in alert.title
    assert set(discounts) <= set(alert.related) and discounts
    assert all(alert.alert_id in store.alerts[d].related for d in discounts)
    # With no sales at that price in 7 days, the episode moves to observation.
    sweep_until(data, date(2026, 9, 10), date(2026, 9, 10))
    assert alert.episode_status == "under_observation"


def test_structural_margin_below_the_minimum_goes_to_the_digest(data):
    new = sweep_until(data, date(2026, 9, 30), date(2026, 9, 30))
    food = [store.alerts[i] for i in new if store.alerts[i].entity.entity_id == "Alimentos"]
    assert food and all(a.inbox == "digest" for a in food)
    assert in_inbox(new) == []


def test_alternatives_respect_the_floor_and_mandatory_steps(data, monkeypatch):
    for variable in ("CENTINELA_DATOS", "KIT_DIR", "DATABASE_URL"):
        monkeypatch.delenv(variable, raising=False)
    data.rise(["H1", "H2"], RISE, 80.0)
    [alert] = in_inbox(sweep_until(data, RISE, RISE))
    queries = {q.query_id: q for q in CustomerEvidence(lambda c: data.snapshot(c))(alert, None) if True} \
        if False else {q.query_id: q for q in __import__("agents.margin", fromlist=["evidence"]).evidence(data.snapshot(RISE), alert)}
    annex = rows(by_name(queries, "pricing_simulation"))
    assert annex and all(f["status"] == "NO_DISPONIBLE" for f in annex)        # no source: the annex does not block
    alternatives = margin_alternatives(queries)
    assert [a.action_id for a in alternatives] == ["adjust_margin_floor_list", "restore_previous_margin", "floor_and_renegotiate"]
    for a in alternatives:
        assert any("OPE-POL-007" in p.description and p.type == "task" for p in a.steps)
        assert a.allowed_roles == ["management"]
        for sku, list_price in a.parameters["list_prices"].items():
            assert list_price*0.95 >= 80/(1-0.25)           # net price with the recent discount ≥ Home floor
    assert alternatives[0].parameters["list_prices"] == {"H1": 120.0, "H2": 120.0}
    assert alternatives[1].parameters["list_prices"] == {"H1": 140.0, "H2": 140.0}
    assert "PRX" in alternatives[2].steps[-2].description
    with pytest.raises(ActionNotAllowed):
        validate(alternatives[0], {**alternatives[0].parameters, "list_prices": {"H1": 101.0, "H2": 101.0}})


def _analysis(queries):
    review = by_name(queries, "supplier_price_review")
    row = rows(review)[0]
    return {"what_happened": "PRX subió el costo de dos SKU de Hogar sin ajuste de la lista.",
            "cause": {"text": "Alza de costo del proveedor sin revisión de precio.", "confidence": "high",
                      "status": "observed_fact", "query_ids": [review.query_id]},
            "claims": [{"text": f"El costo subió {str(row['rise_pct']).replace('.', ',')}%.",
                              "values": [row["rise_pct"]], "query_id": review.query_id,
                              "references": [{"column": "rise_pct", "row": 0, "value": row["rise_pct"], "unit": "%",
                                               "entity": "PRX", "cutoff_date": str(review.cutoff_date)}]}],
            "risks_and_assumptions": ["La reacción de la demanda al precio no está medida."]}


def test_agent_flow_approves_and_executes_in_sandbox(data, monkeypatch):
    monkeypatch.setenv("MARGEN_SIMULACION_PRICING", "0")
    data.rise(["H1", "H2"], RISE, 80.0)
    [alert] = in_inbox(sweep_until(data, RISE, RISE))
    s = data.snapshot(RISE)
    queries = {q: store.queries[q] for q in alert.evidence_refs}
    total, failures = verify_analysis(_analysis(queries), queries, [], strict=True)
    assert not failures and total >= 1                                  # supplier entity and unit accepted
    claude = FakeClaude({"LlmAnalysis": [_analysis(queries)],
        "StrategistDrafting": [{"recommended_action": "adjust_margin_floor_list",
                                "summary": "Ajustar la lista al piso de margen de Hogar.",
                                "risks": ["El volumen puede bajar con el aumento."]}],
        "DeciderResponse": [decider_ok("adjust_margin_floor_list")]})
    orchestrator = Orchestrator(claude, store, CustomerEvidence(lambda cutoff: s))
    store.change_status(alert.alert_id, AlertStatus.in_analysis, "test")
    orchestrator.analyze(alert.alert_id)
    package = store.packages[alert.alert_id]
    assert alert.status == AlertStatus.proposal and len(package.alternatives) == 3
    assert "OPE-POL-007" in claude.calls[0]["messages"][0]["content"]
    decision = HumanDecision(decision="approve", action_id="adjust_margin_floor_list", package_version=1, **MANAGEMENT)
    store.decide(alert.alert_id, decision)
    orchestrator.resume(alert.alert_id, decision)
    artifacts = store.sandbox[f"{alert.alert_id}:adjust_margin_floor_list:v1"]["artifacts"]
    assert {"task", "commercial_condition", "contact_draft"} <= {a["type"] for a in artifacts}
    assert alert.status == AlertStatus.executed


def test_api_margin_control(monkeypatch, data):
    from core import app as api
    data.rise(["H1", "H2"], RISE, 80.0)
    cutoff = date(2026, 8, 22)
    monkeypatch.setattr(api, "source", lambda c: data.snapshot(c))
    store.simulated_date = cutoff
    customer = TestClient(api.app)
    r = customer.get("/margin/control")
    assert r.status_code == 200
    body = r.json()
    [review] = body["reviews"]
    assert review["supplier_id"] == "PRX" and review["status"] == "on_time" and review["alert_id"] is None
    home = next(l for l in body["lines"] if l["line"] == "Hogar")
    assert home["status"] == "drop" and len(home["series"]) == m.SERIES_WINDOWS
    assert customer.post("/simulation/evaluate").status_code == 200
    body = customer.get("/margin/control").json()
    assert body["reviews"][0]["alert_id"] in store.alerts
    assert next(l for l in body["lines"] if l["line"] == "Hogar")["explained_by"] == body["reviews"][0]["alert_id"]
    store.simulated_date = date(2025, 12, 15)
    assert customer.get("/margin/control").status_code == 422


def test_analyze_refuses_a_margin_cause_without_evidence_at_the_cutoff(monkeypatch, data):
    """The Inbox refresh still answers synchronously when the scenario can no longer compute its evidence."""
    from types import SimpleNamespace
    from core import app as api
    from core.store import Store
    local = Store()
    local.simulated_date = date(2026, 8, 22)
    alert = local.alerts['A-0001'].model_copy(update={
        'alert_id': 'P-1', 'type': 'price_outside_list', 'episode': m.price_episode('H3', 80), 'data_version': 'v',
        'status': AlertStatus.new, 'simulated_date': local.simulated_date}, deep=True)
    local.alerts['P-1'] = alert
    monkeypatch.setattr(api, 'store', local)
    monkeypatch.setattr(api, 'source', lambda c: data.snapshot(c))
    monkeypatch.setattr(api, 'orchestrator', SimpleNamespace(supports=lambda a: True))
    r = TestClient(api.app).post('/alerts/P-1/analyze')
    assert r.status_code == 409 and 'without_evidence' in r.text
    assert local.alerts['P-1'].status == AlertStatus.new

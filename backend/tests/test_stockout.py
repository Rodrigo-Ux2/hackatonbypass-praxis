"""Stockout: coverage and overdue order per OPE-POL-007, projection against the next arrival,
supplier options with risk-benefit and JEV evaluation (or fallback) per option."""
from datetime import date, timedelta

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from agents.actions import rows, by_name
from agents.executor import ActionNotAllowed, validate
from agents.research import CustomerEvidence
from agents.jev import JevClient
from agents.orchestrator import Orchestrator
from agents.stockout import stockout_alternatives
from contracts.alert import AlertStatus
from contracts.package import HumanDecision
from data import stockout as q
from data.customers import Snapshot
from inventory.data import from_tables
from inventory.features import origin_rows
from core.app import store
from tests.fakes import FakeClaude, decider_ok
from lookout import stockout as lookout

START, END = date(2026, 5, 1), date(2026, 9, 30)
EXPIRES = date(2026, 8, 27)          # the PRA order does not arrive
ARRIVES = date(2026, 9, 5)           # arrives late
MANAGEMENT = {"user": "gerencia.comercial", "role": "management"}
# SKU: (supplier, class, cost); all of Beverages (minimum 18%) with list 100.
SKUS = {"B1": ("PRA", "A", 60.0), "B2": ("PRB", "A", 50.0), "B3": ("PRC", "B", 70.0), "B4": ("PRC", "C", 70.0)}
LEAD = {"PRA": 8, "PRB": 3, "PRC": 6}


class Kit:
    """Demand of 10 units per day per SKU in Medellín; B1 has an overdue order on Aug 27."""

    def __init__(self, receives_late=True):
        self.stock, self.orders, self.detail, self.lines = [], [], [], []
        self.purchase_orders = [  # on-time history of each supplier
            *[{"po_id": f"OC-H{i}{s}", "supplier_id": SKUS[s][0], "sku": s, "warehouse_id": "BOD-MDE",
               "po_date": str(date(2026, 5, 1)+timedelta(days=20*i)), "expected_date": str(date(2026, 5, 8)+timedelta(days=20*i)),
               "received_date": str(date(2026, 5, 8)+timedelta(days=20*i)), "quantity": 200} for i in range(4) for s in SKUS],
            {"po_id": "OC-VENCE", "supplier_id": "PRA", "sku": "B1", "warehouse_id": "BOD-MDE", "po_date": "2026-08-19",
             "expected_date": str(EXPIRES), "received_date": str(ARRIVES) if receives_late else "", "quantity": 400}]
        n = 0
        day = START
        while day <= END:
            for sku in SKUS:
                on_hand = self.on_hand(sku, day)
                self.stock.append({"date": str(day), "warehouse_id": "BOD-MDE", "sku": sku, "initial_stock": on_hand+10,
                                   "inputs": 0, "outflows": 10, "final_stock": on_hand})
                n += 1
                order = {"order_id": f"P{n}", "date": str(day), "customer_id": "C1", "salesperson_id": "V01",
                          "city": "Medellín", "status": "Facturado", "channel": "Televenta"}
                self.orders.append(order)
                self.detail.append({"order_id": f"P{n}", "sku": sku, "quantity": 10, "net_value": 950.0})
                self.lines.append({**order, "sku": sku, "line": "Bebidas", "abc_class": SKUS[sku][1],
                                    "supplier_id": SKUS[sku][0], "quantity": 10, "list_price": 100.0,
                                    "unit_price": 100.0, "discount_pct": 5.0, "special_approval": "N",
                                    "net_value": 950.0, "unit_cost": SKUS[sku][2]})
            day += timedelta(days=1)
        self.receives_late = receives_late

    @staticmethod
    def on_hand(sku, day):
        if sku == "B1":
            # 160 units on Aug 26, dropping 10 per day; the overdue order replenishes 400 on Sep 5.
            base = 160-10*(day-date(2026, 8, 26)).days
            if day < date(2026, 8, 1):
                return 400
            return max(0, base) + (400 if day >= ARRIVES else 0)
        if sku == "B3":   # class B with 5 days of coverage; its order arrives on time
            return 50
        if sku == "B4":   # class C below its minimum: no automatic action
            return 30
        return 1000

    def tables(self, cutoff):
        products = pd.DataFrame([{"sku": s, "line": "Bebidas", "supplier_id": p, "abc_class": c, "unit": "UND"}
                                  for s, (p, c, _) in SKUS.items()])
        suppliers = pd.DataFrame([{"supplier_id": p, "name": p, "lead_time_days": l, "country": "Colombia"} for p, l in LEAD.items()])
        purchase_orders = pd.DataFrame(self.purchase_orders + [
            {"po_id": "OC-B3", "supplier_id": "PRC", "sku": "B3", "warehouse_id": "BOD-MDE", "po_date": str(cutoff-timedelta(days=3)),
             "expected_date": str(cutoff+timedelta(days=2)), "received_date": "", "quantity": 300}])
        return from_tables(pd.DataFrame(self.stock), pd.DataFrame(self.orders), pd.DataFrame(self.detail), products,
                            purchase_orders, suppliers, cutoff=cutoff, catalog_date=END)

    def snapshot(self, cutoff):
        prices = [{"sku": s, "effective_date": "2025-10-01", "list_price": 100.0} for s in SKUS]
        costs = [{"sku": s, "supplier_id": p, "effective_date": "2025-10-01", "unit_cost": c} for s, (p, _, c) in SKUS.items()]
        customers = [{"customer_id": "C1", "segment": "Minoristas", "salesperson_id": "V01", "city": "Medellín",
                     "signup_date": "2025-01-01", "term_days": 30, "credit_limit": 1000000}]
        return Snapshot(cutoff, self.orders, self.lines, customers, prices=prices, costs=costs)


class FixedModel:
    """LightGBM double: 12 units per day for the whole period."""
    metadata = {"target": "orders", "trained_until": "2026-07-31", "validation": {}, "limitations": []}

    def forecast(self, data, cutoff, months):
        frame = origin_rows(data.daily, cutoff, months)
        frame["forecast_demand"] = 12.0*frame.period_days
        frame["method"] = "lightgbm"
        return frame


@pytest.fixture
def kit():
    return Kit()


def row(control, sku):
    return next((f for f in control["rows"] if f["sku"] == sku), None)


def test_coverage_policy_and_formula_come_from_the_catalog(kit):
    r = q.rules(EXPIRES)
    assert r["coverage"] == {"A": 10, "B": 7, "C": 5} and r["critical_days"] == 5
    assert q.rules(date(2025, 12, 31)) is None
    c = q.replenishment_control(kit.snapshot(EXPIRES), kit.tables(EXPIRES))
    b3 = row(c, "B3")
    assert b3["coverage_days"] == 5.0 and b3["status"] == "below_min"      # 50 ÷ 10 of 30-day outflows


def test_overdue_order_and_stockout_before_any_arrival_is_danger(kit):
    assert row(q.replenishment_control(kit.snapshot(EXPIRES-timedelta(days=1)), kit.tables(EXPIRES-timedelta(days=1))), "B1") is None
    f = row(q.replenishment_control(kit.snapshot(EXPIRES), kit.tables(EXPIRES)), "B1")
    assert f["status"] == "in_danger" and f["overdue_po"] == "OC-VENCE" and f["overdue_po_units"] == 400
    assert f["days_until_stockout"] == 15.0 and f["estimated_stockout_date"] == date(2026, 9, 11)
    assert f["next_arrival"] is None and f["days_without_stock_without_action"] == 15     # up to the 30-day horizon
    assert f["sales_in_risk_cop"] == 15*10*95 and f["demand_method"] == "avg_outflows_30d"


def test_the_order_that_arrives_late_is_not_visible_future(kit):
    # On Aug 27 the table already carries a received_date of Sep 5: it must not count as received or as the next arrival.
    f = row(q.replenishment_control(kit.snapshot(EXPIRES), kit.tables(EXPIRES)), "B1")
    assert f["next_arrival"] is None
    assert row(q.replenishment_control(kit.snapshot(ARRIVES+timedelta(days=1)), kit.tables(ARRIVES+timedelta(days=1))), "B1") is None


def test_ml_model_demand_changes_the_projection(kit):
    f = row(q.replenishment_control(kit.snapshot(EXPIRES), kit.tables(EXPIRES), FixedModel()), "B1")
    assert f["demand_method"] == "lightgbm" and f["projected_daily_demand"] == 12.0
    assert f["days_until_stockout"] == 12.5 and f["ml_recommended_quantity"] is not None


def test_alternate_suppliers_with_history_and_estimated_cost(kit):
    s, data = kit.snapshot(EXPIRES), kit.tables(EXPIRES)
    f = row(q.replenishment_control(s, data), "B1")
    suppliers = {p["supplier_id"]: p for p in q.line_suppliers(s, data, f)}
    assert suppliers["PRA"]["current_is"] and suppliers["PRA"]["open_delayed_orders"] == 1
    assert suppliers["PRA"]["compliance_pct"] == 80.0                  # 4 on time out of 5 overdue at the cutoff
    assert suppliers["PRB"]["unit_cost_cop"] == 50 and not suppliers["PRB"]["sku_supplied_has"]
    assert suppliers["PRC"]["unit_cost_cop"] == 70 and suppliers["PRB"]["estimated_arrival"] == EXPIRES+timedelta(days=3)


def test_options_show_risk_benefit_and_margin_effect(kit):
    s, data = kit.snapshot(EXPIRES), kit.tables(EXPIRES)
    f = row(q.replenishment_control(s, data), "B1")
    options = {o["option"]: o for o in q.options(s, data, f, q.line_suppliers(s, data, f))}
    assert set(options) == {"expedite_current_supplier", "change_supplier", "alternate_supplier_bridge"}
    change, bridge = options["change_supplier"], options["alternate_supplier_bridge"]
    assert change["supplier_id"] == "PRB" and change["arrives_before_stockout"] and change["days_without_stock_with_option"] == 0
    assert change["quantity"] == 400 > bridge["quantity"] == 180                # replaces the order; the bridge covers 8+10 days
    assert change["total_cost_difference_cop"] == 400*(50-60) and change["unit_margin_pct"] == 47.4
    assert change["net_benefit_cop"] == change["protected_margin_cop"]-change["total_cost_difference_cop"]
    assert q.salvageable(f, list(options.values())) == "salvageable"


def test_lookout_one_alert_per_sku_warehouse_and_normalizes_on_receipt(kit):
    new = lookout.sweep(store, kit.snapshot(EXPIRES), kit.tables(EXPIRES))
    alerts = [store.alerts[i] for i in new]
    inbox = [a for a in alerts if a.inbox == "inbox"]
    assert [a.entity.entity_id for a in inbox] == ["B1:BOD-MDE"]
    assert "OC-VENCE" in inbox[0].title and inbox[0].severity == "high"
    assert {a.entity.entity_id: a.inbox for a in alerts}.get("B3:BOD-MDE") == "digest"   # class B, the order arrives on time
    assert "B4:BOD-MDE" not in {a.entity.entity_id for a in alerts}                       # class C: no automatic action
    assert lookout.sweep(store, kit.snapshot(EXPIRES), kit.tables(EXPIRES)) == []
    day = ARRIVES+timedelta(days=1)
    lookout.sweep(store, kit.snapshot(day), kit.tables(day))
    assert inbox[0].episode_status == "under_observation"


def test_alternatives_include_policy_steps_and_are_immutable(kit):
    lookout.sweep(store, kit.snapshot(EXPIRES), kit.tables(EXPIRES))
    alert = next(a for a in store.alerts.values() if a.entity.entity_id == "B1:BOD-MDE")
    queries = {c: store.queries[c] for c in alert.evidence_refs}
    alternatives = stockout_alternatives(queries)
    assert [a.action_id for a in alternatives] == ["expedite_current_supplier", "change_supplier", "alternate_supplier_bridge"]
    for a in alternatives:
        assert "OC-VENCE" in a.steps[0].description and a.steps[0].type == "contact_draft"   # contact the same day
        assert "Margen unitario" in a.consequences and "Beneficio neto estimado" in a.consequences
    change = alternatives[1]
    assert "nunca ha suministrado" in change.consequences["Cumplimiento del proveedor"]
    assert any("cancelar la OC" in p.description for p in change.steps)
    with pytest.raises(ActionNotAllowed):
        validate(change, {**change.parameters, "supplier_id": "PRC"})


def _response_jev(payload):
    responses = {}
    for key, question in payload["questions"].items():
        if question["type"] == "choice":
            options = list(question["criteria"])
            probs = {o: (.6 if i == 1 else .4/(len(options)-1)) for i, o in enumerate(options)}
            responses[key] = {"type": "choice", "choice": options[1], "probabilities": probs, "confidence": .7}
        else:
            value = (.9 if key == "danger" else .8 if key.startswith("success:change") else .55 if key.startswith("success:")
                     else .35 if key.startswith("risk:change") else .2 if key.startswith("risk:") else
                     .05 if key.startswith("injection:") else .9)
            responses[key] = {"type": "noul", "noul": value}
    return {"model": "jev-1.13.0", "answers": responses, "usage": {"input_tokens": 900, "output_tokens": 20}}


def _analysis(queries):
    r = by_name(queries, "sku_replenishment")
    f = rows(r)[0]
    return {"what_happened": "La orden de PRA no llegó y no hay otra entrega programada.",
            "cause": {"text": "Incumplimiento de entrega del proveedor.", "confidence": "high", "status": "observed_fact",
                      "query_ids": [r.query_id]},
            "claims": [{"text": f"Quedan {str(f['days_until_stockout']).replace('.', ',')} días de stock.",
                              "values": [f["days_until_stockout"]], "query_id": r.query_id,
                              "references": [{"column": "days_until_stockout", "row": 0, "value": f["days_until_stockout"],
                                               "unit": "días", "entity": "B1", "cutoff_date": str(r.cutoff_date)}]}],
            "risks_and_assumptions": ["El costo del proveedor alterno es una estimación."]}


def _orchestrate(kit, monkeypatch, jev=None, decider=None):
    monkeypatch.setattr(lookout, "load_inventory", lambda cutoff: (kit.tables(cutoff), None))
    s = kit.snapshot(EXPIRES)
    store.simulated_date = EXPIRES
    [ident] = [i for i in lookout.sweep(store, s, kit.tables(EXPIRES)) if store.alerts[i].inbox == "inbox"]
    queries = {c: store.queries[c] for c in store.alerts[ident].evidence_refs}
    script = {"LlmAnalysis": [_analysis(queries)],
             "StrategistDrafting": [{"recommended_action": "change_supplier", "summary": "Comprar al proveedor alterno.",
                                     "risks": ["El alterno no ha suministrado este SKU."]}]}
    if decider:
        script["DeciderResponse"] = [decider]
    claude = FakeClaude(script)
    orchestrator = Orchestrator(claude, store, CustomerEvidence(lambda cutoff: s), jev=jev)
    store.change_status(ident, AlertStatus.in_analysis, "test")
    orchestrator.analyze(ident)
    return ident, orchestrator, claude


def test_jev_validates_the_danger_and_evaluates_each_option(kit, monkeypatch):
    sent = []
    jev = JevClient("test", transport=lambda p: sent.append(p) or _response_jev(p))
    ident, orchestrator, _ = _orchestrate(kit, monkeypatch, jev=jev)
    package = store.packages[ident]
    ev = package.options_evaluation
    assert ev.supplier == "jev" and ev.danger_probability == .9 and not ev.calibrated_in_domain
    by_option = {o.action_id: o for o in ev.options}
    assert by_option["change_supplier"].success_probability == .8 and by_option["change_supplier"].risk_probability == .35
    assert {"danger", "success:change_supplier", "risk:alternate_supplier_bridge"} <= set(sent[0]["questions"])
    assert "replenishment" in sent[0]["state"]["computed_evidence"]
    decision = HumanDecision(decision="approve", action_id="change_supplier", package_version=1, **MANAGEMENT)
    store.decide(ident, decision)
    orchestrator.resume(ident, decision)
    artifacts = store.sandbox[f"{ident}:change_supplier:v1"]["artifacts"]
    assert {"contact_draft", "commercial_condition", "task"} <= {a["type"] for a in artifacts}
    assert store.alerts[ident].status == AlertStatus.executed


def test_without_jev_the_fallback_evaluates_the_options(kit, monkeypatch):
    decider = {**decider_ok("change_supplier"), "danger_probability": .4,
               "options": [{"action_id": a, "success_probability": .5, "risk_probability": .3}
                            for a in ("expedite_current_supplier", "change_supplier", "alternate_supplier_bridge")]}
    ident, _, claude = _orchestrate(kit, monkeypatch, decider=decider)
    package = store.packages[ident]
    assert package.options_evaluation.supplier == "alternative" and len(package.options_evaluation.options) == 3
    assert package.recommendation.discrepancy          # the evaluator does not confirm the danger (0.4 < 0.5)
    assert "danger_probability" in claude.calls[-1]["messages"][0]["content"]


def test_api_replenishment_risk(kit, monkeypatch):
    from core import app as api
    monkeypatch.setattr(api, "source", lambda c: kit.snapshot(c))
    monkeypatch.setattr(lookout, "load_inventory", lambda cutoff: (kit.tables(cutoff), None))
    store.simulated_date = EXPIRES
    customer = TestClient(api.app)
    r = customer.get("/inventory/risk")
    assert r.status_code == 200
    b1 = next(f for f in r.json()["rows"] if f["sku"] == "B1")
    assert b1["status"] == "in_danger" and b1["alert_id"] is None
    assert customer.post("/simulation/evaluate").status_code == 200
    b1 = next(f for f in customer.get("/inventory/risk").json()["rows"] if f["sku"] == "B1")
    assert b1["alert_id"] in store.alerts and b1["inbox"] == "inbox"

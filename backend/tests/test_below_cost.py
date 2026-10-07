"""Below-cost sales: immediate notification per salesperson, cause without blaming whoever was not responsible, verified mini report."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from agents.actions import rows, by_name
from agents.errors import AgentFailure
from agents.report import inform, draft
from data import below_cost as b
from data.customers import Snapshot
from core.app import store
from tests.fakes import FakeClaude
from lookout import below_cost as lookout

DAY = date(2026, 9, 2)
CITY = {"V01": "Cali", "V02": "Cali", "V03": "Cali", "V04": "Cali"}


class Data:
    """Retailers (10% cap) with list 100 and cost 60; all sell daily with a 5% discount."""

    def __init__(self):
        self.orders, self.lines, self.n = [], [], 0
        day = date(2026, 8, 1)
        while day <= date(2026, 9, 30):
            for v in CITY:
                self.line(day, v)
            day += timedelta(days=1)

    def line(self, day, salesperson, discount=5.0, price=100.0, cost=60.0, quantity=10, sku="P1"):
        self.n += 1
        order = {"order_id": f"PED-{self.n}", "date": day.isoformat(), "customer_id": f"C-{salesperson}",
                  "salesperson_id": salesperson, "city": CITY[salesperson], "status": "Facturado", "channel": "Televenta"}
        self.orders.append(order)
        self.lines.append({**order, "sku": sku, "line": "Aseo", "abc_class": "A", "supplier_id": "PR1",
                            "quantity": quantity, "list_price": 100.0, "unit_price": price,
                            "discount_pct": discount, "special_approval": "N",
                            "net_value": round(quantity*price*(1-discount/100)), "unit_cost": cost})

    def snapshot(self, cutoff):
        customers = [{"customer_id": f"C-{v}", "segment": "Minoristas", "salesperson_id": v, "city": c,
                     "signup_date": "2025-01-01", "term_days": 30, "credit_limit": 1000000} for v, c in CITY.items()]
        prices = [{"sku": s, "effective_date": "2025-10-01", "list_price": 100.0} for s in ("P1", "P2")]
        return Snapshot(cutoff, [p for p in self.orders if p["date"] <= str(cutoff)],
                        [l for l in self.lines if l["date"] <= str(cutoff)], customers, prices=prices)


@pytest.fixture
def data():
    d = Data()
    d.line(DAY, "V01", discount=0, price=50.0)                    # price off the list: 10×(60−50) = 100
    d.line(DAY, "V02", discount=0, price=50.0)                    # same price: possibly a wrongly loaded price
    d.line(DAY, "V03", discount=45.0)                              # 45% with a 10% cap: 10×(60−55) = 50
    d.line(DAY, "V04", discount=5.0, cost=98.0, sku="P2")         # list that does not cover the cost: 10×(98−95) = 30
    return d


def test_causes_classified_with_the_policy(data):
    today = b.day_sales(data.snapshot(DAY)).set_index("salesperson_id")
    assert today.loc["V01", "cause"] == "price_outside_list" and today.loc["V01", "loss_cop"] == 100
    assert today.loc["V03", "cause"] == "discount_over_cap" and today.loc["V03", "loss_cop"] == 50
    assert today.loc["V04", "cause"] == "list_does_not_cover_cost" and today.loc["V04", "loss_cop"] == 30
    assert b.day_sales(data.snapshot(date(2025, 12, 31))).empty


def test_facts_say_who_how_much_and_whether_it_is_a_lot(data):
    queries = {q.query_id: q for q in b.facts(data.snapshot(DAY), "V01", DAY)}
    r = rows(by_name(queries, "summary_below_salesperson_cost"))[0]
    assert r["day_loss_cop"] == 100 and r["other_salespeople_same_price"] == "V02"
    assert r["attributable_lines_at_salesperson"] == 1 and r["active_salespeople"] == 4
    assert r["margin_30d_cop"] == 30*350-100             # 30 days of 10 × (95 − 60), minus the day's loss
    assert r["day_loss_pct_margin_30d"] == round(100*100/r["margin_30d_cop"], 2) and r["seriousness"] == "low"


def test_every_loss_notifies_the_manager_without_blaming_for_a_stale_list(data):
    store.simulated_date = DAY
    new = lookout.sweep(store, data.snapshot(DAY))
    alerts = {store.alerts[i].entity.entity_id: store.alerts[i] for i in new}
    assert set(alerts) == {"V01", "V02", "V03", "V04"}
    assert all(a.inbox == "inbox" and a.impact.impact_type == "realized_loss" for a in alerts.values())
    assert "la lista no cubre el costo" in alerts["V04"].title
    assert alerts["V01"].report.generated_by == "template" and "V02 usó el mismo precio" in alerts["V01"].report.who
    assert "Comercial debe revisar el precio" in alerts["V04"].report.who
    assert sum(e.type == "manager_notification" for e in store.event_log) == 4
    assert lookout.sweep(store, data.snapshot(DAY)) == []           # same day: it is not repeated


def test_another_sale_updates_the_same_dossier_and_closes_without_repeating(data):
    data.line(DAY+timedelta(days=1), "V01", discount=0, price=50.0)
    store.simulated_date = DAY
    [first] = [i for i in lookout.sweep(store, data.snapshot(DAY)) if store.alerts[i].entity.entity_id == "V01"]
    store.simulated_date = DAY+timedelta(days=1)
    assert lookout.sweep(store, data.snapshot(DAY+timedelta(days=1))) == []
    alert = store.alerts[first]
    assert alert.impact.amount_cop == 200 and "acumula $ 200" in alert.title
    day = DAY+timedelta(days=1+b.CLOSURE_DAYS)
    lookout.sweep(store, data.snapshot(day))
    assert alert.episode_status == "under_observation"


def _queries(data):
    return {q.query_id: q for q in b.facts(data.snapshot(DAY), "V01", DAY)}


def _report(**kw):
    base = {"headline": "V01 vendió bajo la lista y la empresa perdió $ 100.",
            "what_happened": "Facturó P1 a $ 50 con lista de $ 100.", "who": "V01, posiblemente por un precio mal cargado.",
            "seriousness": "Gravedad baja.", "salesperson_contribution": "Es un vendedor con margen positivo.",
            "what_to_do": ["Confirmar la aprobación escrita de la Gerencia General."]}
    return {**base, **kw}


def test_claude_drafts_with_verified_figures(data):
    claude = FakeClaude({"LlmReport": [_report()]})
    report = draft(_queries(data), claude)
    assert report.generated_by == "claude" and report.verified_figures >= 3
    assert "precio mal cargado" in claude.calls[0]["system"]


def test_invented_figure_retries_and_if_it_insists_template_remains(data):
    claude = FakeClaude({"LlmReport": [_report(headline="Perdió $ 999.999."), _report()]})
    assert draft(_queries(data), claude).generated_by == "claude"
    assert len(claude.calls) == 2 and "999.999" in claude.calls[1]["messages"][-1]["content"]
    stubborn = FakeClaude({"LlmReport": [_report(headline="Perdió $ 999.999.")]*2})
    assert draft(_queries(data), stubborn).generated_by == "template"
    down = FakeClaude({"LlmReport": [AgentFailure("model_unavailable", "sin red")]})
    assert draft(_queries(data), down).generated_by == "template"


def test_the_background_task_saves_the_claude_report(data):
    store.simulated_date = DAY
    [ident] = [i for i in lookout.sweep(store, data.snapshot(DAY)) if store.alerts[i].entity.entity_id == "V01"]
    inform(store, ident, FakeClaude({"LlmReport": [_report()]}))
    assert store.alerts[ident].report.generated_by == "claude"
    assert [e for e in store.event_log if e.type == "drafted_manager_report"]


def test_api_does_not_send_notification_to_agents_and_manager_marks_it_reviewed(monkeypatch, data):
    from core import app as api
    monkeypatch.setattr(api, "source", lambda cutoff: data.snapshot(cutoff))
    monkeypatch.setattr(api, "orchestrator", type("Orq", (), {"supports": lambda self, a: a.type != "sale_below_cost",
                                                             "analyze": lambda self, ident, retry=False: None})())
    monkeypatch.setattr(api.stockout_lookout, "sweep", lambda store, snapshot: [])
    store.simulated_date = DAY
    customer = TestClient(api.app)
    created = customer.post("/simulation/evaluate").json()["created_alerts"]
    ident = next(i for i in created if store.alerts[i].type == "sale_below_cost" and store.alerts[i].inbox == "inbox")
    assert store.alerts[ident].status == "new"                # it does not enter the agents graph
    r = customer.post(f"/alerts/{ident}/reviewed", json={"user": "cfo.demo", "role": "management", "note": "Hablé con V01"})
    assert r.status_code == 200 and r.json()["episode_status"] == "closed"
    assert customer.post(f"/alerts/{ident}/reviewed", json={"user": "x", "role": "commercial"}).status_code == 403


def _salesperson(salesperson="V01"):
    return next(a for a in store.alerts.values() if a.type == 'sale_below_cost' and a.entity.entity_id == salesperson)


def test_second_sale_of_the_same_day_notifies_and_does_not_repeat_for_unrelated_changes(data):
    store.simulated_date = DAY
    lookout.sweep(store, data.snapshot(DAY))
    alert = _salesperson()
    first_version = alert.report.generated_at
    data.line(DAY, "V01", price=40, discount=0)
    assert lookout.sweep(store, data.snapshot(DAY)) == []
    assert alert.impact.amount_cop == 300
    assert alert.report.generated_at != first_version
    notices = [e for e in store.event_log if e.type == 'manager_notification' and e.alert_id == alert.alert_id]
    assert len(notices) == 2 and notices[-1].data['day_loss_cop'] == 300
    data.line(DAY, "V02")  # the source's fingerprint changes, but not its below-cost sales
    lookout.sweep(store, data.snapshot(DAY))
    assert len([e for e in store.event_log if e.type == 'manager_notification']) == 5


def test_review_and_restore_does_not_reopen_the_same_sales_but_does_a_new_one(data):
    from core import app as api
    store.simulated_date = DAY
    lookout.sweep(store, data.snapshot(DAY))
    alert = _salesperson()
    customer = TestClient(api.app)
    input = {'user': 'manager', 'role': 'management', 'note': 'Revisado con Comercial'}
    assert customer.post(f'/alerts/{alert.alert_id}/reviewed', json=input).status_code == 200
    # Deduplication survives serialization/restart; it does not depend on the process cache.
    store._restore(store._snapshot())
    assert lookout.sweep(store, data.snapshot(DAY)) == []
    assert _salesperson().episode_status == 'closed'
    data.line(DAY, 'V01', price=40, discount=0)
    lookout.sweep(store, data.snapshot(DAY))
    effective = _salesperson()
    assert effective.alert_id == alert.alert_id and effective.episode_status == 'active'
    assert effective.date_closure is None and effective.reason_closure is None
    assert effective.impact.amount_cop == 300
    assert any(e.type == 'reviewed_notification' and e.data['note'] == input['note'] for e in store.event_log)


def test_new_sale_after_review_on_another_day_opens_episode(data):
    from core import app as api
    store.simulated_date = DAY
    lookout.sweep(store, data.snapshot(DAY))
    previous = _salesperson()
    TestClient(api.app).post(f'/alerts/{previous.alert_id}/reviewed', json={'user': 'manager', 'role': 'management'})
    data.line(DAY+timedelta(days=1), 'V01', price=40, discount=0)
    store.simulated_date += timedelta(days=1)
    [new] = lookout.sweep(store, data.snapshot(store.simulated_date))
    assert new != previous.alert_id and store.alerts[new].impact.amount_cop == 200
    assert previous.episode_status == 'closed' and previous.impact.amount_cop == 100


def test_invoiced_excludes_cancelled_pending_tie_and_future_sales():
    d = Data()
    for status in ('Cancelado', 'Pendiente de despacho'):
        d.line(DAY, 'V01', price=40, discount=0)
        d.orders[-1]['status'] = d.lines[-1]['status'] = status
    d.line(DAY, 'V01', price=60, discount=0)  # equal to the cost, there is no loss
    d.line(DAY+timedelta(days=1), 'V01', price=40, discount=0)
    assert b.day_sales(d.snapshot(DAY)).empty
    assert len(b.day_sales(d.snapshot(DAY+timedelta(days=1)))) == 1


def test_without_list_or_segment_invents_no_cause_and_zero_margin_is_serializable():
    d = Data()
    d.orders.clear(); d.lines.clear()
    d.line(DAY, 'V01', price=0, discount=0)
    s = d.snapshot(DAY)
    s.prices = []
    s.customers['C-V01']['segment'] = 'Desconocido'
    queries = {q.query_id: q for q in b.facts(s, 'V01', DAY)}
    r = rows(by_name(queries, 'summary_below_salesperson_cost'))[0]
    assert r['main_cause'] == 'to_verify' and r['margin_30d_pct'] is None
    assert r['episode_loss_pct_margin_30d'] is None and r['seriousness'] == 'high'
    [ident] = lookout.sweep(store, s)
    assert 'null' in store.alerts[ident].model_dump_json()
    assert all(m.name != 'episode_loss_pct_margin_30d' for m in store.alerts[ident].metrics)


def test_needs_no_policy_to_detect_a_loss():
    d = Data()
    day = date(2025, 12, 30)
    d.line(day, 'V01', price=50, discount=0)
    [ident] = lookout.sweep(store, d.snapshot(day))
    assert store.alerts[ident].impact.amount_cop == 100
    assert store.alerts[ident].policy_refs == []


def test_immediate_api_does_not_invoke_other_detectors_and_publishes_before_the_model(monkeypatch, data):
    from core import app as api
    from agents import report as report_module
    store.simulated_date = DAY
    monkeypatch.setattr(api, 'source', lambda cutoff: data.snapshot(cutoff))
    monkeypatch.setattr(api, 'orchestrator', None)
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'clave-falsa-de-prueba')
    published = []
    monkeypatch.setattr(store, 'publish', lambda type, data: published.append((type, data)))
    class Immediate(FakeClaude):
        def structured(self, **kw):
            assert len([e for e in published if e[0] == 'notification']) == 4
            assert not getattr(store._local, 'active', False)
            return super().structured(**kw)
    text = _report(headline='Venta con pérdida registrada.', what_happened='Venta facturada bajo costo.',
                     who='Vendedor registrado en el pedido.', salesperson_contribution='El margen bruto aporta contexto.')
    claude = Immediate({'LlmReport': [text] * 4})
    monkeypatch.setattr(report_module, 'configured_client', lambda: claude)
    monkeypatch.setattr(api, '_sweep_all', lambda _: pytest.fail('No debe ejecutar el barrido general'))
    customer = TestClient(api.app)
    r = customer.post('/sales/evaluate')
    assert r.status_code == 200 and len(r.json()['created_alerts']) == 4
    assert len(claude.calls) == 4
    assert all(t['status'] == 'completed' for t in store.jobs.values())
    assert customer.post('/sales/evaluate').json()['created_alerts'] == []
    assert len(claude.calls) == 4  # idempotent re-read, also for the model's spend


def test_api_without_source_and_review_with_stale_version(monkeypatch, data):
    from core import app as api
    customer = TestClient(api.app)
    monkeypatch.setattr(api, 'source', None)
    assert customer.post('/sales/evaluate').status_code == 503
    store.simulated_date = DAY
    lookout.sweep(store, data.snapshot(DAY))
    alert = _salesperson()
    version = alert.report.generated_at.isoformat()
    data.line(DAY, 'V01', price=40, discount=0)
    lookout.sweep(store, data.snapshot(DAY))
    r = customer.post(f'/alerts/{alert.alert_id}/reviewed', json={
        'user': 'manager', 'role': 'management', 'generated_report_at': version})
    assert r.status_code == 409 and alert.episode_status == 'active'


def test_stale_report_does_not_overwrite_new_sale(data):
    store.simulated_date = DAY
    lookout.sweep(store, data.snapshot(DAY))
    alert = _salesperson()
    class SaleDuringDrafting(FakeClaude):
        def structured(self, **kw):
            data.line(DAY, 'V01', price=40, discount=0)
            lookout.sweep(store, data.snapshot(DAY))
            return super().structured(**kw)
    inform(store, alert.alert_id, SaleDuringDrafting({'LlmReport': [_report()]}))
    assert alert.report.generated_by == 'template' and '$ 300' in alert.report.headline


def test_losses_are_not_presented_as_money_at_risk(data):
    from core import app as api
    store.alerts.clear()
    store.simulated_date = DAY
    lookout.sweep(store, data.snapshot(DAY))
    r = TestClient(api.app).get('/alerts?type=sale_below_cost').json()
    assert r['total_in_risk_cop'] == 0 and len(r['alerts']) == 4


def test_does_not_accept_other_salesperson_or_product_prices_as_contribution(data):
    other = FakeClaude({'LlmReport': [_report(who='V99 hizo esta venta.')] * 2})
    assert draft(_queries(data), other).generated_by == 'template'
    # 50 exists as a unit price, but not as this salesperson's margin.
    cross_figure = FakeClaude({'LlmReport': [_report(salesperson_contribution='Aportó $ 50 de margen bruto.')] * 2})
    assert draft(_queries(data), cross_figure).generated_by == 'template'


def test_restored_queue_drafts_without_orchestrator_and_failure_does_not_spend_again(monkeypatch, data):
    from agents import report as report_module
    from core.jobs import process_one
    from core import app as api
    store.simulated_date = DAY
    lookout.sweep(store, data.snapshot(DAY))
    alert = _salesperson()
    store.enqueue('inform', alert.alert_id, {'version': alert.report.generated_at.isoformat()})
    store._restore(store._snapshot())
    down = FakeClaude({'LlmReport': [AgentFailure('model_unavailable', 'sin red')]})
    monkeypatch.setattr(report_module, 'configured_client', lambda: down)
    assert process_one(store, None)
    assert _salesperson().report.generated_by == 'template' and _salesperson().report.attempted_drafting
    assert not process_one(store, None)
    # Even if it is evaluated again, reports with an exhausted attempt are not queued again.
    store.alerts = {alert.alert_id: _salesperson()}
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'clave-falsa-de-prueba')
    monkeypatch.setattr(api, 'source', lambda cutoff: data.snapshot(cutoff))
    monkeypatch.setattr(api, 'orchestrator', None)
    # Keep only sales of the salesperson already notified in this read.
    data.lines = [l for l in data.lines if l['salesperson_id'] == 'V01']
    assert TestClient(api.app).post('/sales/evaluate').status_code == 200
    assert len(down.calls) == 1

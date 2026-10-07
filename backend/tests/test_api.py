import json
import os
from datetime import date, timedelta

import psycopg
from fastapi.testclient import TestClient

from agents.orchestrator import Orchestrator
from contracts.alert import Alert, AlertStatus, Metric, PolicyRef, Severity, AlertType, valid_transition
from contracts.api import ResultVerification
from core import app as application
from core.store import EXAMPLE_DATA
from core.app import store, app
from tests.fakes import FakeClaude, script_ok
from lookout import DataUnavailable
from lookout.detection import Detection, Merge

customer = TestClient(app)
USER = {"user": "manager", "role": "management", "package_version": 1}


def test_example_data_meets_contracts_and_references():
    assert store.alerts
    for alert in store.alerts.values():
        refs = set(alert.evidence_refs) | set(alert.impact.query_ids) | {m.query_id for m in alert.metrics}
        assert refs <= store.queries.keys(), alert.alert_id


def test_test_package_cites_existing_queries(proposal_a0001):
    package = store.packages["A-0001"]
    assert {a.query_id for a in package.claims} <= store.queries.keys()


def test_inbox_sorted_by_impact_and_total():
    body = customer.get("/alerts", params={"inbox": "inbox"}).json()
    amounts = [a["impact"]["amount_cop"] for a in body["alerts"]]
    assert amounts == sorted(amounts, reverse=True)
    assert body["total_in_risk_cop"] == sum(amounts)
    assert all(a["inbox"] == "inbox" for a in body["alerts"])


def test_detail_carries_package_and_cited_queries(proposal_a0001):
    body = customer.get("/alerts/A-0001").json()
    cited = {a["query_id"] for a in body["package"]["claims"]}
    assert cited <= {c["query_id"] for c in body["queries"]}


def test_missing_alert_returns_uniform_error():
    r = customer.get("/alerts/NO-EXISTE")
    assert r.status_code == 404
    assert r.json()["code"] == "not_found"


def test_historical_proposal_requires_reanalysis(proposal_a0001):
    r = customer.post("/alerts/A-0001/decision", json={"decision": "approve", "option_id": "cash_only_orders", **USER})
    assert r.status_code == 409
    assert not store.sandbox
    assert customer.get("/event_log").json()["integrates"] is True


def test_reject_without_reason_is_invalid(proposal_a0001):
    r = customer.post("/alerts/A-0001/decision", json={"decision": "reject", **USER})
    assert r.status_code == 422 and r.json()["code"] == "validation"


def test_deciding_outside_proposal_is_conflict():
    r = customer.post("/alerts/A-0003/decision", json={"decision": "reject", "reason": "No aplica en esta bodega", **USER})
    assert r.status_code == 409 and r.json()["code"] == "invalid_transition"


def test_action_outside_alternatives_is_conflict(proposal_a0001):
    r = customer.post("/alerts/A-0001/decision", json={"decision": "approve", "option_id": "block_all", **USER})
    assert r.status_code == 409 and r.json()["code"] == "option_not_allowed"


def test_log_detects_tampering(proposal_a0001):
    customer.post("/alerts/A-0001/decision", json={"decision": "approve", "option_id": "required__cash_only_orders__review_credit_limit", **USER})
    store.event_log[0].data["to"] = "rejected"
    assert customer.get("/event_log").json()["integrates"] is False


def test_clock_does_not_pass_the_last_day():
    store.restart(None)
    assert customer.post("/simulation/advance", params={"days": 5}).json()["simulated_date"] == "2026-09-30"
    assert customer.post("/simulation/restart", params={"day": "2027-01-01"}).status_code == 422


def test_life_cycle():
    assert valid_transition(AlertStatus.proposal, AlertStatus.approved)
    assert not valid_transition(AlertStatus.new, AlertStatus.approved)
    assert valid_transition(AlertStatus.resolved, AlertStatus.error)



def _with_fake_orchestrator(monkeypatch):
    def evidence(alert, scenario):
        return [store.queries[q].model_copy(update={"cutoff_date": alert.simulated_date}) for q in ("Q-0001", "Q-0002", "Q-0003")]
    class ClockAwareFake(FakeClaude):
        def structured(self, **kwargs):
            if kwargs['schema'].__name__ == 'LlmAnalysis':
                for claim in self.script['LlmAnalysis'][0]['claims']:
                    for ref in claim.get('references', []):
                        ref['cutoff_date'] = str(store.simulated_date)
            return super().structured(**kwargs)
    monkeypatch.setattr(application, "orchestrator", Orchestrator(ClockAwareFake(script_ok()), store, evidence))


def test_analyze_without_credentials_returns_503(monkeypatch):
    monkeypatch.setattr(application, "orchestrator", None)
    r = customer.post("/alerts/A-0001/analyze")
    assert r.status_code == 503 and r.json()["code"] == "without_credentials"


def test_analyze_unsupported_type_is_conflict(monkeypatch):
    _with_fake_orchestrator(monkeypatch)
    # All the types in the example data already have a scenario: one that does not have it yet is used.
    without_scenario = store.alerts["A-0007"].model_copy(update={"alert_id": "A-9000", "type": AlertType.delayed_po})
    monkeypatch.setitem(store.alerts, "A-9000", without_scenario)
    r = customer.post("/alerts/A-9000/analyze")
    assert r.status_code == 409 and r.json()["code"] == "type_not_supported"


def test_analyze_and_approve_end_to_end(monkeypatch):
    _with_fake_orchestrator(monkeypatch)
    assert customer.post("/alerts/A-0001/analyze").status_code == 202
    detail = customer.get("/alerts/A-0001").json()
    assert detail["alert"]["status"] == "proposal" and detail["package"]["recommendation"]["action_strategist_id"]
    r = customer.post("/alerts/A-0001/decision", json={"decision": "approve", "option_id": "required__cash_only_orders__review_credit_limit", **USER})
    assert r.status_code == 200
    assert customer.get("/alerts/A-0001").json()["alert"]["status"] == "executed"


def test_reanalyzing_proposal_generates_another_version(monkeypatch):
    _with_fake_orchestrator(monkeypatch)
    customer.post("/alerts/A-0001/analyze")
    version = store.packages['A-0001'].package_version
    _with_fake_orchestrator(monkeypatch)
    r = customer.post("/alerts/A-0001/analyze")
    assert r.status_code == 202
    assert store.packages['A-0001'].package_version == version + 1


def test_decision_during_analysis_is_conflict(monkeypatch):
    _with_fake_orchestrator(monkeypatch)
    store.change_status("A-0001", AlertStatus.in_analysis, "test")
    r = customer.post("/alerts/A-0001/decision", json={"decision": "approve", "option_id": "required__cash_only_orders__review_credit_limit", **USER})
    assert r.status_code == 409 and r.json()["code"] == "invalid_transition"


def test_edit_with_disallowed_params_is_conflict(monkeypatch):
    _with_fake_orchestrator(monkeypatch)
    customer.post("/alerts/A-0001/analyze")
    r = customer.post("/alerts/A-0001/decision", json={
        "decision": "edit", "option_id": "required__cash_only_orders__review_credit_limit", "parameters": {"customer_id": "C9999"}, **USER})
    assert r.status_code == 422 and r.json()["code"] == "invalid_parameters"
    assert customer.get("/alerts/A-0001").json()["alert"]["status"] == "proposal"


def _fake_lookout(cutoffs):
    """It always detects C0496's arrears, with the example alert as a template."""
    template = next(a for a in json.loads(EXAMPLE_DATA.read_text(encoding="utf-8"))["alerts"]
                     if a["alert_id"] == "A-0001")

    def review(cutoff):
        cutoffs.append(cutoff)
        assemble = lambda alert_id: Alert.model_validate({**template, "alert_id": alert_id, "simulated_date": cutoff})
        return [Detection(type=AlertType.growing_arrears, cause_key="customer:C0496", queries=[], assemble=assemble)]
    return review


def test_restart_on_a_day_discards_later_example_alerts():
    customer.post("/simulation/restart", params={"day": "2026-07-12"})
    assert customer.get("/alerts").json()["alerts"] == []


def test_advance_detects_one_alert_per_cause_and_analyzes_it(monkeypatch):
    _with_fake_orchestrator(monkeypatch)
    cutoffs = []
    monkeypatch.setattr(application, "lookout", _fake_lookout(cutoffs))
    customer.post("/simulation/restart", params={"day": "2026-07-12"})
    r = customer.post("/simulation/advance").json()
    assert r["simulated_date"] == "2026-07-13" and len(r["created_alerts"]) == 1
    alert = customer.get(f"/alerts/{r['created_alerts'][0]}").json()["alert"]
    assert alert["status"] == "proposal" and alert["simulated_date"] == "2026-07-13"
    assert customer.post("/simulation/advance", params={"days": 3}).json()["created_alerts"] == []
    assert cutoffs == [date(2026, 7, 13), date(2026, 7, 16)]


def test_without_orchestrator_the_detected_alert_stays_new(monkeypatch):
    monkeypatch.setattr(application, "lookout", _fake_lookout([]))
    customer.post("/simulation/restart", params={"day": "2026-07-12"})
    (alert_id,) = customer.post("/simulation/advance").json()["created_alerts"]
    assert store.alerts[alert_id].status == AlertStatus.new


def test_if_the_lookout_cannot_reach_the_database_the_clock_does_not_advance(monkeypatch):
    def down(cutoff):
        raise DataUnavailable("No se pudo consultar la base de datos (OperationalError)")
    monkeypatch.setattr(application, "lookout", down)
    customer.post("/simulation/restart", params={"day": "2026-07-12"})
    r = customer.post("/simulation/advance")
    assert r.status_code == 503 and r.json()["code"] == "data_unavailable"
    assert customer.get("/simulation").json()["simulated_date"] == "2026-07-12"


def test_missing_view_in_the_source_returns_503_with_the_migration_and_does_not_advance(monkeypatch):
    def without_view(cutoff):
        raise psycopg.errors.UndefinedTable('relation "centinela.v_eventos_pedidos" does not exist')
    monkeypatch.setattr(application, "lookout", None)
    monkeypatch.setattr(application, "monitor", None)
    monkeypatch.setattr(application, "source", without_view)
    customer.post("/simulation/restart", params={"day": "2026-07-12"})
    r = customer.post("/simulation/advance")
    assert r.status_code == 503 and r.json()["code"] == "data_unavailable"
    assert "UndefinedTable" in r.json()["message"] and "migraciones" in r.json()["message"]
    assert customer.get("/simulation").json()["simulated_date"] == "2026-07-12"


def test_receivables_control_without_database_returns_503(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    r = customer.get("/receivables/control")
    assert r.status_code == 503 and r.json()["code"] == "without_base"


def _fake_monitor(calls, results):
    """Verification scripted per horizon; it cites its own recorded query."""
    def verify(alert, execution, horizon):
        calls.append((execution, horizon))
        query = store.queries["Q-0003"].model_copy(update={"query_id": f"Q-seg-{horizon}"})
        follow_up = ResultVerification(
            horizon_days=horizon, execution_date=execution, review_date=execution + timedelta(days=horizon),
            result=results[horizon], label="pagó", active_problem=False, summary="Revisión de prueba.",
            metrics=[Metric(name="pct_recovered", value=100, unit="%", query_id=query.query_id)])
        return follow_up, [query]
    return verify


def _executed_alert(monkeypatch) -> str:
    """Detects on 2026-07-13, analyzes with the fake Claude and approves: it is executed on that simulated day."""
    _with_fake_orchestrator(monkeypatch)
    monkeypatch.setattr(application, "lookout", _fake_lookout([]))
    customer.post("/simulation/restart", params={"day": "2026-07-12"})
    (alert_id,) = customer.post("/simulation/advance").json()["created_alerts"]
    customer.post(f"/alerts/{alert_id}/decision", json={"decision": "approve", "option_id": "required__cash_only_orders__review_credit_limit", **USER})
    assert store.alerts[alert_id].status == AlertStatus.executed
    return alert_id


def test_verifies_result_at_each_horizon_and_closes_when_resolved(monkeypatch):
    alert_id = _executed_alert(monkeypatch)
    calls = []
    monkeypatch.setattr(application, "monitor", _fake_monitor(calls, {7: "in_progress", 30: "resolved", 60: "unresolved"}))
    customer.post("/simulation/advance", params={"days": 6})
    assert calls == []
    customer.post("/simulation/advance", params={"days": 31})  # crosses the 7 and 30 horizons in a single advance
    customer.post("/simulation/advance", params={"days": 31})
    execution = date(2026, 7, 13)
    assert calls == [(execution, 7), (execution, 30)]
    detail = customer.get(f"/alerts/{alert_id}").json()
    assert detail["alert"]["status"] == "resolved"
    assert [s["horizon_days"] for s in detail["verifications"]] == [7, 30]
    assert {"Q-seg-7", "Q-seg-30"} <= {c["query_id"] for c in detail["queries"]}
    assert customer.get("/event_log").json()["integrates"] is True


def test_if_verification_cannot_reach_the_database_nothing_changes(monkeypatch):
    alert_id = _executed_alert(monkeypatch)
    def down(alert, execution, horizon):
        raise DataUnavailable("No se pudo consultar la base de datos (OperationalError)")
    monkeypatch.setattr(application, "monitor", down)
    r = customer.post("/simulation/advance", params={"days": 7})
    assert r.status_code == 503 and customer.get("/simulation").json()["simulated_date"] == "2026-07-13"
    assert store.verifications == {} and store.alerts[alert_id].status == AlertStatus.executed


def _detection(type, key, cutoff, inbox="inbox", **extra):
    template = next(a for a in json.loads(EXAMPLE_DATA.read_text(encoding="utf-8"))["alerts"]
                     if a["alert_id"] == "A-0001")
    assemble = lambda alert_id: Alert.model_validate({**template, "alert_id": alert_id, "type": type, "cause_key": key,
                                                    "inbox": inbox, "simulated_date": cutoff})
    return Detection(type=type, cause_key=key, queries=[], assemble=assemble, **extra)


def test_receivables_suppressed_with_open_trend_and_concentration_merges(monkeypatch):
    covered = (AlertType.growing_arrears, "customer:C0496")
    concentration = Merge(type=AlertType.growing_arrears, cause_key="customer:C0496", severity=Severity.critical,
                           metrics=[Metric(name="receivables_concentration", value=14.1, unit="%", query_id="Q-0003")],
                           policy_refs=[PolicyRef(code="FIN-POL-004", section="5")])
    monkeypatch.setattr(application, "lookout", lambda cutoff: [
        _detection(AlertType.growing_arrears, "customer:C0496", cutoff),
        _detection(AlertType.overdue_receivables, "customer:C0496:bucket:16_30", cutoff, "digest", suppressed_by=covered),
        _detection(AlertType.receivables_concentration, "customer:C0496", cutoff, merge=concentration),
    ])
    customer.post("/simulation/restart", params={"day": "2026-07-12"})
    (alert_id,) = customer.post("/simulation/advance").json()["created_alerts"]
    alert = store.alerts[alert_id]
    assert alert.type == "growing_arrears" and alert.grouped_alerts == 2 and alert.severity == "critical"
    assert "receivables_concentration" in {m.name for m in alert.metrics}
    assert customer.post("/simulation/advance").json()["created_alerts"] == []  # nor is the merge repeated
    assert store.alerts[alert_id].grouped_alerts == 2


def test_without_open_trend_concentration_creates_its_alert_and_digest_is_not_analyzed_alone(monkeypatch):
    _with_fake_orchestrator(monkeypatch)
    merge = Merge(type=AlertType.growing_arrears, cause_key="customer:C0061", severity=Severity.critical,
                    metrics=[], policy_refs=[])
    monkeypatch.setattr(application, "lookout", lambda cutoff: [
        _detection(AlertType.overdue_receivables, "customer:C0061:bucket:over_60", cutoff, "digest"),
        _detection(AlertType.receivables_concentration, "customer:C0061", cutoff, merge=merge),
    ])
    customer.post("/simulation/restart", params={"day": "2026-07-12"})
    digest, own = (store.alerts[i] for i in customer.post("/simulation/advance").json()["created_alerts"])
    assert digest.status == AlertStatus.new  # Digest: only with the Analyze button
    assert own.type == "receivables_concentration" and own.status == AlertStatus.proposal


def _source_at_cutoff(monkeypatch, sweeps):
    """Fake source: records the cutoff of each snapshot sweep without reading data."""
    monkeypatch.setattr(application, "source", lambda cutoff: cutoff)
    monkeypatch.setattr(application, "_sweep_all", lambda snapshot: sweeps.append(snapshot) or [])


def test_refresh_moves_to_last_day_with_data_and_detects_only_once(monkeypatch):
    cutoffs, sweeps = [], []
    monkeypatch.setattr(application, "lookout", _fake_lookout(cutoffs))
    _source_at_cutoff(monkeypatch, sweeps)
    customer.post("/simulation/restart", params={"day": "2026-07-12"})
    r = customer.post("/cutoff/update").json()
    assert r["simulated_date"] == "2026-09-30" and len(r["created_alerts"]) == 1
    # On the last day, it repeats the detection (SQL Lookout included) without duplicating the cause.
    assert customer.post("/cutoff/update").json() == {"simulated_date": "2026-09-30", "created_alerts": []}
    assert cutoffs == sweeps == [date(2026, 9, 30), date(2026, 9, 30)]


def test_refresh_without_source_returns_503():
    r = customer.post("/cutoff/update")
    assert r.status_code == 503 and r.json()["code"] == "without_source"


def test_on_api_start_it_catches_up_with_the_source(monkeypatch):
    cutoffs, sweeps = [], []
    monkeypatch.setattr(application, "lookout", _fake_lookout(cutoffs))
    _source_at_cutoff(monkeypatch, sweeps)
    customer.post("/simulation/restart", params={"day": "2026-07-12"})
    with TestClient(app) as started:
        assert started.get("/simulation").json()["simulated_date"] == "2026-09-30"
    with TestClient(app):
        pass  # already up to date: it does not detect again when the API restarts
    assert cutoffs == sweeps == [date(2026, 9, 30)]


def test_root_env_does_not_override_process_variables(monkeypatch, tmp_path):
    from core.env import load_env
    file = tmp_path / ".env"
    file.write_text("CENTINELA_PRUEBA_A=archivo\nCENTINELA_PRUEBA_B=archivo\n", encoding="utf-8")
    monkeypatch.setenv("CENTINELA_PRUEBA_B", "process")
    monkeypatch.delenv("CENTINELA_PRUEBA_A", raising=False)
    monkeypatch.setenv("CENTINELA_ENV_FILE", "")
    load_env()
    assert "CENTINELA_PRUEBA_A" not in os.environ  # empty disables loading
    monkeypatch.setenv("CENTINELA_ENV_FILE", str(file))
    load_env()
    assert os.environ["CENTINELA_PRUEBA_A"] == "archivo" and os.environ["CENTINELA_PRUEBA_B"] == "process"
    monkeypatch.delenv("CENTINELA_PRUEBA_A")


def test_reviewing_data_retries_failed_analyses(monkeypatch):
    _with_fake_orchestrator(monkeypatch)
    monkeypatch.setattr(application, "lookout", None)
    _source_at_cutoff(monkeypatch, [])
    store.change_status("A-0001", AlertStatus.in_analysis, "test")
    store.change_status("A-0001", AlertStatus.error, "orchestrator")
    r = customer.post("/cutoff/update").json()
    assert r["created_alerts"] == [] and store.alerts["A-0001"].status == "proposal"


def test_api_retry_after_provider_error_preserves_consumed_budget(monkeypatch):
    from agents.errors import AgentFailure
    monkeypatch.setenv('AGENT_MAX_LLM_CALLS','1')
    _with_fake_orchestrator(monkeypatch)
    fake=FakeClaude({'LlmAnalysis':[AgentFailure('model_unavailable','offline')]})
    application.orchestrator._dependencies.claude=fake
    assert customer.post('/alerts/A-0001/analyze').status_code==202
    ident=store.threads['A-0001']
    assert store.alerts['A-0001'].status=='error'
    assert customer.post('/alerts/A-0001/analyze').status_code==202
    assert store.threads['A-0001']==ident and len(fake.calls)==1
    assert store.packages['A-0001'].stop_reason=='budget_exhausted'
    detail=customer.get(f'/alerts/A-0001/analyses/{ident}').json()
    assert detail['budget']['llm_calls']==1 and detail['contexts'] and detail['current']

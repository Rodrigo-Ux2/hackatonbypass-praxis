"""Decision memory: precedents of similar cases and history per action for the Analyst and the Strategist."""
from datetime import date

from agents.memory import memory, text
from contracts.alert import AlertStatus, AlertType
from contracts.api import ResultVerification
from contracts.package import HumanDecision
from core.app import store
from tests.fakes import script_ok
from tests.test_graph import _run

MANAGEMENT = {"user": "cfo", "role": "management"}


def _copy(alert_id, entity=None, type=None):
    alert = store.alerts["A-0001"].model_copy(deep=True)
    alert.alert_id = alert_id
    if entity:
        alert.entity.entity_id = entity
    if type:
        alert.type = type
    store.alerts[alert_id] = alert
    return alert


def _decision(alert_id, recommended, **data):
    store.decisions.append({'alert_id': alert_id, 'simulated_date': '2026-09-01', 'recommended_action': recommended,
                               **HumanDecision(**MANAGEMENT, **data).model_dump(mode='json')})


def _seed():
    _copy("A-0901")                       # same customer C0496
    _copy("A-0902", entity="C0777")      # another customer, same type
    _copy("A-0903", type=AlertType.churning_customer)  # another type: does not count
    store.decisions.append({'alert_id': 'A-0901', 'simulated_date': '2026-08-01', 'decision': 'edit',
                               'action_id': 'cash_only_orders', 'recommended_action': 'cash_only_orders',
                               'previous_params': {'note': '', 'term_days': 2},
                               'parameters': {'note': 'Llamar antes', 'term_days': 5}, **MANAGEMENT})
    _decision("A-0901", "cash_only_orders", decision="approve", action_id="cash_only_orders")
    _decision("A-0902", "dispatches_block", decision="reject", category_reason="disproportionate_action",
              reason="Es un cliente estratégico con acuerdo verbal")
    _decision("A-0903", "diagnosis_contact", decision="reject", reason="No aplica a este tipo de alerta")
    store.verifications["A-0901"] = [ResultVerification(
        horizon_days=30, execution_date=date(2026, 8, 1), review_date=date(2026, 8, 31), result='resolved',
        label='pagó', active_problem=False, summary='Pagó lo vencido', metrics=[])]


def test_precedents_sorted_by_proximity_with_reason_changes_and_result():
    _seed()
    precedents, history = memory(store, store.alerts["A-0001"])
    assert [p.alert_id for p in precedents] == ["A-0901", "A-0902"]
    edited, rejected = precedents
    assert edited.proximity == "same_entity" and edited.decision == "edited"
    assert edited.changes == "nota: '' → 'Llamar antes'; plazo_dias: 2 → 5"
    assert edited.result == "resuelta a 30 días (pagó)"
    assert rejected.proximity == "same_type" and rejected.category_reason == "disproportionate_action"
    by_action = {h.action_id: h for h in history}
    assert by_action["cash_only_orders"].model_dump(exclude={'action_id'}) == {
        'recommended': 1, 'approved': 1, 'edited': 1, 'rejected': 0, 'resolved': 1, 'unresolved': 0}
    assert by_action["dispatches_block"].rejected == 1 and "diagnosis_contact" not in by_action
    block = text(precedents, history)
    assert "la acción era desproporcionada: <motivo>Es un cliente estratégico" in block
    assert "<cambios>nota" in block and "Resultado: resuelta a 30 días (pagó)" in block


def test_without_previous_decisions_it_says_so():
    assert text([], []) == 'No hay decisiones previas de la gerencia en casos parecidos.'


def test_rejection_without_category_counts_as_other():
    _copy("A-0904", entity="C0888")
    _decision("A-0904", "review_credit_limit", decision="reject", reason="No me convence la propuesta")
    precedents, _ = memory(store, store.alerts["A-0001"])
    assert precedents[0].category_reason == "other" and "otro motivo" in text(precedents)


def test_memory_reaches_the_analyst_the_strategist_and_the_package():
    _seed()
    _, claude = _run(script_ok())
    analyst = claude.calls[0]["messages"][0]["content"]
    strategist = next(l for l in claude.calls if l["schema"] == "StrategistDrafting")["messages"][0]["content"]
    assert "A-0902" in analyst and "Historial de cada acción" not in analyst
    assert "Historial de cada acción" in strategist and "dispatches_block: recomendada 1" in strategist
    package = store.packages["A-0001"]
    assert [p.alert_id for p in package.precedents] == ["A-0901", "A-0902"]
    assert {h.action_id for h in package.actions_history} == {"cash_only_orders", "dispatches_block"}
    assert store.alerts["A-0001"].status == AlertStatus.proposal


def test_the_decision_saves_the_recommendation_and_the_category():
    _, _ = _run(script_ok())
    store.decide("A-0001", HumanDecision(decision="reject", reason="El cliente ya pagó por transferencia",
                                             category_reason="already_handled", package_version=1, **MANAGEMENT))
    record = store.decisions[-1]
    assert record["recommended_action"] == "required__cash_only_orders__review_credit_limit" and record["category_reason"] == "already_handled"

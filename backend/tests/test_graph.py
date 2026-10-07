"""Decision graph v3: policy-preserving options, bounded reasoning and human gate."""
from datetime import timedelta

import pytest

from agents.errors import AgentFailure
from agents.executor import ActionNotAllowed
from agents.orchestrator import Orchestrator
from contracts.alert import AlertStatus
from contracts.package import HumanDecision
from core.app import store
from tests.fakes import FakeClaude, analysis_ok, invented_analysis, script_ok

MANAGEMENT = {'user': 'gerencia.general', 'role': 'management'}
ACTION = 'required__cash_only_orders__review_credit_limit'


def _example_evidence(alert, scenario):
    return [store.queries[q] for q in ('Q-0001', 'Q-0002', 'Q-0003')]


def _run(script, evidence=_example_evidence, **kwargs):
    claude = FakeClaude(script)
    orchestrator = Orchestrator(claude, store, evidence, **kwargs)
    store.change_status('A-0001', AlertStatus.in_analysis, 'test')
    orchestrator.analyze('A-0001')
    return orchestrator, claude


def _events(kind):
    return [e for e in store.event_log if e.type == kind]


def test_happy_path_reaches_versioned_proposal_with_mandatory_measures():
    orchestrator, claude = _run(script_ok())
    package = store.packages['A-0001']
    assert package.version_schema == '3.0' and package.analysis_id
    assert package.context_version == 1
    assert package.recommended_option_id == ACTION
    assert all('cash_only_orders' in (a.components or [a.action_id]) for a in package.alternatives)
    assert all('review_credit_limit' in (a.components or [a.action_id]) for a in package.alternatives)
    assert all(o.decision_type == 'ACT' and o.approval_fingerprint for o in package.options)
    assert package.verification.result == 'ok'
    assert orchestrator.paused('A-0001')
    assert len(claude.calls) == 2  # no final LLM decider
    assert len(store.contexts[package.analysis_id]) == 1
    assert _events('agent_node_read') and store.integrates_log()


def test_verification_failure_retries_within_persisted_budget():
    _, claude = _run({**script_ok(), 'LlmAnalysis': [invented_analysis(), analysis_ok()]})
    package = store.packages['A-0001']
    assert package.verification.result == 'ok'
    assert store.analyses[package.analysis_id]['budget']['llm_calls'] == 3
    assert '121' in claude.calls[1]['messages'][-1]['content']


def test_two_invalid_responses_keep_mandatory_measures_without_invented_claims():
    _run({**script_ok(), 'LlmAnalysis': [invented_analysis(), invented_analysis()]})
    package = store.packages['A-0001']
    assert package.stop_reason == 'insufficient_evidence'
    assert not package.claims and package.cause is None
    # The policy plan comes from the deterministic catalog: a failed analysis adds limits, it cannot remove it.
    assert package.obligations and package.alternatives
    assert all(o.decision_type == 'ACT' and o.obligations == package.obligations for o in package.options)
    assert all('insufficient_evidence' in o.uncertainties for o in package.options)
    assert package.recommended_option_id == ACTION


def test_zero_llm_budget_keeps_mandatory_measures_auditable(monkeypatch):
    monkeypatch.setenv('AGENT_MAX_LLM_CALLS', '0')
    _, claude = _run({})
    package = store.packages['A-0001']
    assert package.stop_reason == 'budget_exhausted' and not claude.calls
    assert all(o.decision_type == 'ACT' and 'budget_exhausted' in o.uncertainties for o in package.options)
    assert all('cash_only_orders' in a.components for a in package.alternatives)


def test_optional_jev_absence_does_not_lower_or_block_verified_decision():
    _run(script_ok())
    package = store.packages['A-0001']
    assert package.stop_reason == 'decision_ready'
    assert package.recommendation.decider is None


def test_provider_error_is_visible():
    _run({'LlmAnalysis': [AgentFailure('model_unavailable', 'offline')]})
    assert store.alerts['A-0001'].status == 'error'
    assert _events('agent_error')[-1].data['code'] == 'model_unavailable'


def test_future_evidence_is_not_consumed():
    def future(a, s):
        return [q.model_copy(update={'cutoff_date': a.simulated_date+timedelta(days=1)}) for q in _example_evidence(a, s)]
    _, claude = _run({}, evidence=future)
    assert not claude.calls
    assert _events('agent_error')[-1].data['code'] == 'future_evidence'


def test_approve_rechecks_scoped_evidence_and_executes_once():
    orchestrator, _ = _run(script_ok())
    package = store.packages['A-0001']
    decision = HumanDecision(decision='approve', option_id=ACTION, action_id=ACTION,
                             package_version=package.package_version, **MANAGEMENT)
    orchestrator.validate_decision('A-0001', decision)
    store.decide('A-0001', decision)
    orchestrator.resume('A-0001', decision)
    assert store.alerts['A-0001'].status == 'executed', _events('agent_error')
    assert len(store.sandbox) == 1
    from agents.executor import execute
    alternative = package.alternatives[0]
    execute(store, store.alerts['A-0001'], alternative, alternative.parameters,
            {q.query_id: q for q in _example_evidence(None, None)})
    assert len(store.sandbox) == 1


def test_cited_or_mandatory_change_requires_reanalysis():
    orchestrator, _ = _run(script_ok())
    decision = HumanDecision(decision='approve', option_id=ACTION, package_version=1, **MANAGEMENT)
    q = store.queries['Q-0003']
    index = q.columns.index('credit_limit_cop')
    q.rows[0][index] += 1
    with pytest.raises(ActionNotAllowed, match='evidencia'):
        orchestrator.validate_decision('A-0001', decision)


def test_unrelated_query_and_random_ids_do_not_invalidate():
    initial = _example_evidence(None, None)
    sequence = [initial]
    orchestrator, _ = _run(script_ok(), evidence=lambda a, s: sequence[0])
    sequence[0] = [q.model_copy(deep=True, update={'query_id': q.query_id+'new', 'duration_ms': 900}) for q in initial]
    sequence[0].append(initial[0].model_copy(update={'query_id': 'unrelated', 'name': 'unrelated'}))
    orchestrator.validate_decision('A-0001', HumanDecision(decision='approve', option_id=ACTION,
                                                        package_version=1, **MANAGEMENT))


def test_reject_records_reason_without_execution():
    orchestrator, _ = _run(script_ok())
    decision = HumanDecision(decision='reject', reason='Ya existe una gestión documentada.', package_version=1, **MANAGEMENT)
    store.decide('A-0001', decision)
    orchestrator.resume('A-0001', decision)
    assert not store.sandbox
    assert store.rejections(store.alerts['A-0001'])[0].reason == decision.reason


def test_previous_rejection_reaches_context_and_package():
    store.remember_rejection(store.alerts['A-0001'], 'Se requiere otra investigación documentada.')
    _, claude = _run(script_ok())
    assert 'otra investigación' in claude.calls[0]['messages'][0]['content']
    assert store.packages['A-0001'].applied_memory

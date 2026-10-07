"""Acceptance of the option matrix, temporal boundaries, fallback and new lifecycle."""
from copy import deepcopy
from datetime import date, timedelta
from itertools import product

import pytest
from fastapi.testclient import TestClient

from agents.actions import rows
from agents.context import query_fingerprint
from agents.decision_catalog import build_catalog, ROLES, RECEIVABLES
from agents.errors import AgentFailure
from agents.orchestrator import Orchestrator
from agents.research import CustomerEvidence
from agents.runtime import FixtureSimulator, UnavailableSimulator
from contracts.agentic import OptionType, ScenarioSpec, AnalyticalSignal
from contracts.alert import AlertStatus
from contracts.package import HumanDecision
from core import app as api
from core.store import Store
from core.jobs import process_one
from data.customers import evidence
from tests.fakes import FakeClaude, analysis_ok, drafting_ok
from tests.test_retention import snapshot, prepare_flow
from tests.test_discounts import Data as DiscountsData, WEEK
from tests.test_margin import Data as MarginData, RISE
from tests.test_stockout import Kit, EXPIRES


@pytest.fixture(scope='module')
def scenarios():
    """All nine actual catalogs, using existing calculations and synthetic observations."""
    result = {}
    store = Store()
    base = store.alerts['A-0001']
    for kind in RECEIVABLES:
        a = base.model_copy(update={'type': kind}, deep=True)
        result[kind] = (a, {i: store.queries[i] for i in ('Q-0001','Q-0002','Q-0003')})
    from lookout.customers import detect
    from agents.scenarios import SCENARIOS
    s = snapshot.__wrapped__(); a = list(detect(s))[0]
    result['churning_customer'] = (a, {q.query_id:q for q in CustomerEvidence(lambda c:s)(a,SCENARIOS[a.type])})
    from data.discounts import salesperson_evidence
    d = DiscountsData(); d.line(WEEK, 'V01', discount=18, cost=95)
    s = d.snapshot(); a = base.model_copy(update={'type':'discount_outside_policy'},deep=True)
    result[str(a.type)] = (a, {q.query_id:q for q in salesperson_evidence(s,'V01',WEEK+timedelta(days=6))})
    from data import margin as m
    d = MarginData(); d.rise(['H1','H2'], RISE, 85); d.line(date(2026,9,29),'H3',price=80)
    s = d.snapshot(date(2026,9,30))
    for kind, episode in [('erosion_margin',m.rise_episode('PRX',RISE)),
                          ('price_outside_list',m.price_episode('H3',80))]:
        a = base.model_copy(update={'type':kind,'episode':episode},deep=True)
        result[kind] = (a, {q.query_id:q for q in m.episode_evidence(s,episode)})
    from data.stockout import sku_evidence
    k = Kit(); a = base.model_copy(update={'type':'stockout_stock','simulated_date':EXPIRES}, deep=True)
    qs = sku_evidence(k.snapshot(EXPIRES),k.tables(EXPIRES),None,'B1','BOD-MDE')
    result['stockout_stock'] = (a, {q.query_id:q for q in qs})
    assert set(result) == set(ROLES)
    return result


@pytest.mark.parametrize('kind', sorted(ROLES))
def test_nine_scenarios_options_times_roles(scenarios, kind):
    a, qs = scenarios[kind]
    catalog = build_catalog(a,qs)
    assert catalog.status == 'available', catalog
    types = {o.decision_type for o in catalog.options}
    for decision_type, role in product(OptionType, ('commercial','receivables','management','purchases','unknown')):
        permitted = [o for o in catalog.options if o.decision_type == decision_type and role in o.allowed_roles]
        assert bool(permitted) == (decision_type in types and role in ROLES[kind])
        if decision_type in ('NO_ACTION','SIMULATE') or kind!='churning_customer' and decision_type in ('WAIT','MONITOR'):
            assert not permitted
    for option in catalog.options:
        assert option.obligations == catalog.obligations
        if kind in RECEIVABLES:
            a = next(x for x in catalog.alternatives if x.action_id==option.action_id)
            assert {'cash_only_orders','review_credit_limit'} <= set(a.components)
            assert any('no aumenta el cupo' in p.description for p in a.steps)
        elif kind!='churning_customer':
            a = next(x for x in catalog.alternatives if x.action_id==option.action_id)
            assert set(catalog.obligations) <= {p.description for p in a.steps}


@pytest.mark.parametrize('kind', sorted(ROLES))
def test_missing_data_is_never_no_action(scenarios,kind):
    a, _ = scenarios[kind]
    c = build_catalog(a,{})
    assert c.status=='missing_evidence' and not c.alternatives
    assert not {'NO_ACTION','WAIT','MONITOR','SIMULATE'} & {o.decision_type for o in c.options}


def test_disappeared_trigger_requires_positive_current_complete_evidence(scenarios):
    a, queries = deepcopy(scenarios['discount_outside_policy'])
    q=next(q for q in queries.values() if q.name=='week_discounts_control')
    q.rows[0][q.columns.index('result')]='PASA'
    c=build_catalog(a,queries)
    assert c.status=='no_intervention_needed' and not c.obligations
    assert {o.decision_type for o in c.options}=={'NO_ACTION','WAIT','MONITOR'}
    q.cutoff_date-=timedelta(days=1)
    assert build_catalog(a,queries).status=='missing_evidence'
    q.cutoff_date=a.simulated_date; q.trimmed=True
    assert build_catalog(a,queries).status=='missing_evidence'


def test_stockout_without_quantified_purchase_still_has_mandatory_tasks(scenarios):
    a,queries=deepcopy(scenarios['stockout_stock'])
    q=next(q for q in queries.values() if q.name=='replenishment_options');q.rows=[]
    c=build_catalog(a,queries)
    assert c.status=='available' and c.obligations
    assert all(o.decision_type=='ACT' for o in c.options)
    assert c.alternatives[0].expected_impact.amount_cop is None
    assert set(c.obligations)<={s.description for s in c.alternatives[0].steps}


def test_hash_normalizes_order_and_technical_metadata_but_not_definition(scenarios):
    _, qs=scenarios['growing_arrears']; q=next(q for q in qs.values() if len(q.rows)>1)
    other=q.model_copy(deep=True); other.rows.reverse();other.query_id='random';other.duration_ms=999
    other.columns.reverse();other.rows=[list(reversed(r)) for r in other.rows]
    assert query_fingerprint(q)==query_fingerprint(other)
    other.sql_hash='changed-definition'
    assert query_fingerprint(q)!=query_fingerprint(other)


def test_free_sql_is_not_a_registered_tool(snapshot):
    a=list(__import__('lookout.customers',fromlist=['detect']).detect(snapshot))[0]
    with pytest.raises(AgentFailure,match='escenario'):
        CustomerEvidence(lambda c:snapshot).run_tool(a,'SELECT * FROM secret')


@pytest.mark.parametrize('option,state', [('wait','awaiting_review'),('monitor','awaiting_review'),
    ('investigate','awaiting_input'),('request_information','awaiting_input'),('escalate','awaiting_input')])
def test_non_intervention_states_do_not_execute_or_resolve(monkeypatch,snapshot,option,state):
    store,c,ident=prepare_flow(monkeypatch,snapshot)
    r=c.post(f'/alerts/{ident}/decision',json={'decision':'approve','option_id':option,'package_version':1,
        'user':'manager','role':'management'})
    assert r.status_code==200,r.text
    assert store.alerts[ident].status==state and not store.sandbox and not store.verifications
    assert store.alerts[ident].episode_status=='active'
    assert not api.orchestrator.paused(ident)


def test_request_more_analysis_preserves_question_and_history(monkeypatch,snapshot):
    store,c,ident=prepare_flow(monkeypatch,snapshot)
    old=store.packages[ident]; old_thread=old.analysis_id
    a=api.orchestrator._graph.get_state(api.orchestrator._config(old_thread)).values['analysis']
    api.orchestrator._dependencies.claude=FakeClaude({'LlmAnalysis':[a], 'StrategistDrafting':[
        {'recommended_action':'diagnosis_contact','summary':'Revisar evidencia del contacto.','risks':[]}]})
    r=c.post(f'/alerts/{ident}/decision',json={'decision':'request_more_analysis','package_version':1,
        'reason':'Revisar evidencia del contacto comercial.','user':'manager','role':'management'})
    assert r.status_code==200,r.text
    package=store.packages[ident]
    assert package.package_version==2 and package.analysis_id!=old_thread and old_thread in store.contexts
    assert store.contexts[package.analysis_id][0]['unresolved_questions']==['Revisar evidencia del contacto comercial.']
    assert len(store.decisions)==1 and not store.sandbox


def test_31_days_schedule_only_three_final_cutoff_and_no_worker_cascade():
    store=Store();base=store.alerts['A-0001'];store.alerts={};store.simulated_date=date(2026,7,1)
    for i in range(6):
        a=base.model_copy(deep=True,update={'alert_id':f'case-{i}','status':AlertStatus.awaiting_review,
            'severity':'critical' if i==5 else 'high','simulated_date':store.simulated_date})
        store.alerts[a.alert_id]=a
        store.review_schedule[a.alert_id]={'status':'pending','review_on':f'2026-07-{i+2:02}'}
    store.advance(31)
    assert [j['alert_id'] for j in store.jobs.values()]==['case-5','case-0','case-1']
    assert all(j['data']['cutoff']=='2026-08-01' for j in store.jobs.values())
    seen=[]
    class Worker:
        def analyze(self,ident,retry=False):
            seen.append((ident,store.simulated_date,retry))
            store.alerts[ident].status=AlertStatus.awaiting_review
            store.review_schedule[ident]={'status':'pending','review_on':'2026-08-02'}
    while process_one(store,Worker()): pass
    assert len(seen)==3 and len({i for i,_,_ in seen})==3
    assert sum(r['status']=='pending' for r in store.review_schedule.values())==6
    assert not process_one(store,Worker())
    store.advance(0)
    assert len(store.jobs)==3


@pytest.mark.parametrize('jev', ['low','broken','absent'])
def test_investigation_versions_context_and_jev_fallback_does_not_escalate(jev):
    store=Store();ident='A-0001';qs=[store.queries[i] for i in ('Q-0001','Q-0002','Q-0003')]
    class Evidence:
        def __call__(self,a,s):return qs
        def available_tools(self,a,q):return ['payment_detail']
        def run_tool(self,a,name):return [evidence('payment_detail',a.simulated_date,[{'confirmed':True}],{})]
    class Jev:
        def evaluate(self,*a):
            if jev=='broken': raise AgentFailure('jev_unavailable','offline')
            return {'answers':{'next_step':{'choice':'strategist','probabilities':{'strategist':.55,'investigate':.45}}}}
    analysis=analysis_ok();analysis['requested_tools']=['payment_detail']
    fake=FakeClaude({'LlmAnalysis':[analysis,analysis_ok()],'StrategistDrafting':[drafting_ok()]})
    orq=Orchestrator(fake,store,Evidence(),jev=None if jev=='absent' else Jev())
    store.change_status(ident,AlertStatus.in_analysis,'test');orq.analyze(ident)
    p=store.packages[ident]; revisions=store.contexts[p.analysis_id]
    assert p.stop_reason=='decision_ready' and p.context_version==2
    assert len(revisions)==2 and len(revisions[1]['observations'])==len(revisions[0]['observations'])+1
    assert store.analyses[p.analysis_id]['budget']['tool_rounds']==1
    reads=[e.data for e in store.event_log if e.type=='agent_node_read']
    assert any(r['node']=='analyst' and r['context_version']==2 for r in reads)


def test_simulator_is_isolated_and_operational_port_is_unavailable():
    provider=FixtureSimulator({'sample':{'cost':1}},environment_id='evaluation')
    with pytest.raises(ValueError,match='evaluación aislada'):
        Orchestrator(FakeClaude({}),Store(),lambda a,s:[],simulator=provider)
    spec=ScenarioSpec(scenario_id='sample',as_of=date(2026,6,1))
    assert provider.simulate(spec).provenance.origin=='fixture'
    assert UnavailableSimulator().simulate(spec).status=='unavailable'


def test_no_action_package_records_decision_without_any_llm_or_execution(monkeypatch,scenarios):
    a,queries=deepcopy(scenarios['discount_outside_policy']);a.alert_id='no-action'
    q=next(q for q in queries.values() if q.name=='week_discounts_control')
    q.rows[0][q.columns.index('result')]='PASA'
    store=Store(examples=False);store.simulated_date=a.simulated_date;store.alerts[a.alert_id]=a
    fake=FakeClaude({});orq=Orchestrator(fake,store,lambda a,s:list(queries.values()))
    monkeypatch.setattr(api,'store',store);monkeypatch.setattr(api,'orchestrator',orq);monkeypatch.setattr(api,'source',None)
    c=TestClient(api.app);assert c.post('/alerts/no-action/analyze').status_code==202
    p=store.packages[a.alert_id];assert p.recommended_option_id=='no_action' and not fake.calls
    r=c.post('/alerts/no-action/decision',json={'decision':'approve','option_id':'no_action','package_version':1,
        'user':'manager','role':'management'})
    assert r.status_code==200,r.text
    assert store.alerts[a.alert_id].status=='decision_recorded' and not store.sandbox
    assert not store.verifications and store.alerts[a.alert_id].episode_status=='active'


def test_policy_blocked_is_distinct_from_missing_and_disappeared(scenarios):
    a,queries=deepcopy(scenarios['erosion_margin'])
    q=next(q for q in queries.values() if q.name=='price_options')
    for row in q.rows:row[q.columns.index('floor_margin_pct')]=0
    c=build_catalog(a,queries)
    assert c.status=='policy_blocked' and c.obligations and not c.alternatives
    assert {o.decision_type for o in c.options}=={'ESCALATE'}


def test_approval_bypasses_snapshot_cache_and_catches_mandatory_unquoted_change(monkeypatch,snapshot):
    from data.customers import CachedSource
    from tests.test_kit_compliance import copy
    from agents.executor import ActionNotAllowed
    store,c,ident=prepare_flow(monkeypatch,snapshot)
    current=[snapshot];cached=CachedSource(lambda cutoff:current[0]);cached(snapshot.cutoff)
    api.orchestrator._evidence.source=cached
    current[0]=copy(snapshot,customers=[{**snapshot.customers['C1'],'credit_limit':1}])
    with pytest.raises(ActionNotAllowed,match='evidencia'):
        api.orchestrator.validate_decision(ident,HumanDecision(decision='approve',option_id='diagnosis_contact',
            package_version=1,user='manager',role='management'))


def test_contradictions_are_preserved_and_stop_with_concrete_reason():
    store=Store();a=analysis_ok();a['contradictions']=['Dos fuentes discrepan sobre el saldo.']
    fake=FakeClaude({'LlmAnalysis':[a]})
    orq=Orchestrator(fake,store,lambda a,s:[store.queries[i] for i in ('Q-0001','Q-0002','Q-0003')])
    store.change_status('A-0001',AlertStatus.in_analysis,'test');orq.analyze('A-0001')
    p=store.packages['A-0001']
    assert p.stop_reason=='human_review_required'
    # A contradiction reported by the model is a limitation; it cannot veto the measure of the current bucket.
    assert p.obligations and all(o.decision_type=='ACT' and o.obligations==p.obligations for o in p.options)
    assert all(a['contradictions'][0] in o.uncertainties for o in p.options)
    assert store.contexts[p.analysis_id][-1]['contradictions']==a['contradictions']
    assert len(fake.calls)==1 and not store.sandbox


def test_absent_and_future_optional_signals_do_not_block_observed_policy_action():
    store=Store()
    class Signals:
        def signals(self,a,q):
            return [AnalyticalSignal(signal_id='unavailable',kind='prediction',status='unavailable',
                    as_of=a.simulated_date,method='missing',limitations=['Sin artefacto']),
                AnalyticalSignal(signal_id='future',kind='prediction',status='available',as_of=a.simulated_date,
                    training_cutoff=a.simulated_date+timedelta(days=1),method='forecast',value=.99)]
    fake=FakeClaude({'LlmAnalysis':[analysis_ok()],'StrategistDrafting':[drafting_ok()]})
    orq=Orchestrator(fake,store,lambda a,s:[store.queries[i] for i in ('Q-0001','Q-0002','Q-0003')],signal_provider=Signals())
    store.change_status('A-0001',AlertStatus.in_analysis,'test');orq.analyze('A-0001')
    p=store.packages['A-0001'];signals=store.contexts[p.analysis_id][0]['analytical_signals']
    assert {s['status'] for s in signals}=={'unavailable','stale'}
    assert p.stop_reason=='decision_ready'


def test_no_progress_tool_stops_without_spending_repeated_calls():
    store=Store()
    class Evidence:
        def __call__(self,a,s):return [store.queries[i] for i in ('Q-0001','Q-0002','Q-0003')]
        def available_tools(self,a,q):return ['retry_evidence']
        def run_tool(self,a,n):return []
    a=analysis_ok();a['requested_tools']=['retry_evidence']
    fake=FakeClaude({'LlmAnalysis':[a]});orq=Orchestrator(fake,store,Evidence())
    store.change_status('A-0001',AlertStatus.in_analysis,'test');orq.analyze('A-0001')
    p=store.packages['A-0001']
    assert p.stop_reason=='no_progress' and len(fake.calls)==1
    assert store.analyses[p.analysis_id]['budget']['tool_rounds']==1


def test_repurchase_can_record_no_action_when_remaining_signals_are_absent(monkeypatch,snapshot):
    from tests.test_kit_compliance import _repurchase
    store,c,ident=prepare_flow(monkeypatch,snapshot)
    new=_repurchase(snapshot,snapshot.cutoff)
    store.alerts[ident].closed_by_repurchase=True
    api.orchestrator=Orchestrator(FakeClaude({}),store,CustomerEvidence(lambda cutoff:new))
    assert c.post(f'/alerts/{ident}/analyze').status_code==202
    p=store.packages[ident]
    assert p.recommended_option_id=='no_action'
    r=c.post(f'/alerts/{ident}/decision',json={'decision':'approve','option_id':'no_action','package_version':p.package_version,
        'user':'manager','role':'management'})
    assert r.status_code==200,r.text
    assert store.alerts[ident].status=='decision_recorded' and not store.sandbox


def _example(store):
    return lambda a, s: [store.queries[i] for i in ('Q-0001', 'Q-0002', 'Q-0003')]


def test_transient_provider_failure_is_retried_and_charged(monkeypatch):
    from agents import runtime
    monkeypatch.setattr(runtime.time, 'sleep', lambda s: None)
    store = Store()
    fake = FakeClaude({'LlmAnalysis': [AgentFailure('model_unavailable', '529', retryable=True), analysis_ok()],
                       'StrategistDrafting': [drafting_ok()]})
    orq = Orchestrator(fake, store, _example(store))
    store.change_status('A-0001', AlertStatus.in_analysis, 'test'); orq.analyze('A-0001')
    p = store.packages['A-0001']
    assert p.stop_reason == 'decision_ready'
    assert store.analyses[p.analysis_id]['budget']['llm_calls'] == 3
    assert [e.data['attempt'] for e in store.event_log if e.type == 'agent_provider_retry'] == [1]


def test_non_transient_provider_failure_is_not_retried():
    store = Store()
    fake = FakeClaude({'LlmAnalysis': [AgentFailure('model_unavailable', '401')]})
    orq = Orchestrator(fake, store, _example(store))
    store.change_status('A-0001', AlertStatus.in_analysis, 'test'); orq.analyze('A-0001')
    assert store.alerts['A-0001'].status == 'error' and len(fake.calls) == 1


def test_provider_wait_that_exhausts_time_ends_in_deterministic_package(monkeypatch):
    import time as clock
    from agents import runtime
    monkeypatch.setenv('AGENT_MAX_RUNTIME_SECONDS', '1')
    pause = clock.sleep  # the provider really takes the time; only the retry backoff is skipped
    monkeypatch.setattr(runtime.time, 'sleep', lambda s: None)
    store = Store()

    class Slow(FakeClaude):
        def structured(self, **kwargs):
            pause(1.1)
            return super().structured(**kwargs)
    fake = Slow({'LlmAnalysis': [AgentFailure('model_unavailable', 'timeout', retryable=True)]})
    orq = Orchestrator(fake, store, _example(store))
    store.change_status('A-0001', AlertStatus.in_analysis, 'test'); orq.analyze('A-0001')
    p = store.packages['A-0001']
    assert store.alerts['A-0001'].status == 'proposal' and p.stop_reason == 'budget_exhausted'
    assert all(o.decision_type == 'ACT' and o.obligations for o in p.options)


def test_resumed_run_is_charged_only_active_time():
    from datetime import datetime, timezone
    from agents.runtime import mark_elapsed, rebase, remaining
    from contracts.agentic import AgentBudget
    record = {'budget': AgentBudget(started_at=datetime.now(timezone.utc) - timedelta(hours=2),
                                    elapsed_seconds=30).model_dump(mode='json')}
    rebase(record)  # two hours in error or in the queue are not analysis time
    assert 149 < remaining(AgentBudget.model_validate(record['budget'])) <= 150
    mark_elapsed(record)
    assert AgentBudget.model_validate(record['budget']).elapsed_seconds >= 30


def test_stopped_package_without_obligations_only_escalates(monkeypatch, scenarios):
    monkeypatch.setenv('AGENT_MAX_LLM_CALLS', '0')
    a, queries = deepcopy(scenarios['churning_customer'])
    store = Store(examples=False); store.simulated_date = a.simulated_date; store.alerts[a.alert_id] = a
    orq = Orchestrator(FakeClaude({}), store, lambda al, s: list(queries.values()))
    store.change_status(a.alert_id, AlertStatus.in_analysis, 'test'); orq.analyze(a.alert_id)
    p = store.packages[a.alert_id]
    assert p.stop_reason == 'budget_exhausted' and not p.obligations
    assert [o.decision_type for o in p.options] == ['ESCALATE'] and not p.alternatives


def test_context_revisions_are_stored_by_reference():
    from agents.context import stored_context
    store = Store()
    fake = FakeClaude({'LlmAnalysis': [analysis_ok()], 'StrategistDrafting': [drafting_ok()]})
    orq = Orchestrator(fake, store, _example(store))
    store.change_status('A-0001', AlertStatus.in_analysis, 'test'); orq.analyze('A-0001')
    p = store.packages['A-0001']; entry = store.contexts[p.analysis_id][0]
    assert entry['observations'] == ['Q-0001', 'Q-0002', 'Q-0003'] and 'policies' not in entry
    restored = stored_context(store, p.analysis_id, 1)
    assert [q['query_id'] for q in restored.observations] == entry['observations']
    assert restored.policies == store.policy_sets[store.analyses[p.analysis_id]['policies_ref']] and restored.policies
    events = [e for e in store.event_log if e.type == 'retrieved_knowledge']
    assert events and all(set(i) <= {'knowledge_id', 'version', 'kind', 'status', 'rank', 'method'}
                          for i in events[-1].data['items'])


def test_cause_that_returns_after_no_action_is_queued_for_review():
    from types import SimpleNamespace
    store = Store(); a = store.alerts['A-0001']
    a.status = AlertStatus.decision_recorded
    detection = SimpleNamespace(type=a.type, cause_key=a.cause_key, suppressed_by=None, merge=None)
    assert store._add(detection) is None and store._add(detection) is None
    assert store.review_schedule['A-0001'] == {'review_on': str(store.simulated_date), 'status': 'pending',
                                              'reason': 'recurrence'}
    assert len([e for e in store.event_log if e.type == 'recurrence_after_no_action']) == 1
    store.schedule_reviews(store.simulated_date)
    assert store.alerts['A-0001'].status == 'in_analysis'
    assert any(j['alert_id'] == 'A-0001' and j['data'].get('scheduled_review') for j in store.jobs.values())


def test_recorded_no_action_does_not_suppress_related_detections():
    from core.store import CLOSED
    assert AlertStatus.decision_recorded in CLOSED and AlertStatus.awaiting_review not in CLOSED


def test_hypothesis_population_uses_stable_action_identity():
    from contracts.package import Alternative, ExpectedImpact
    from knowledge.decision_memory import action_key
    impact = ExpectedImpact(formula_id='f', query_ids=['Q'])
    plan = Alternative(action_id='plan_1', description='d', expected_impact=impact, allowed_by='x', owner='o',
                       components=['payment_agreement_call', 'cash_only_orders'])
    assert action_key(plan) == 'cash_only_orders+payment_agreement_call'
    assert action_key(plan.model_copy(update={'action_id': 'plan_2'})) == action_key(plan)
    store = Store()
    fake = FakeClaude({'LlmAnalysis': [analysis_ok()], 'StrategistDrafting': [drafting_ok()]})
    orq = Orchestrator(fake, store, _example(store))
    store.change_status('A-0001', AlertStatus.in_analysis, 'test'); orq.analyze('A-0001')
    keys = {v[-1]['population']['action_id'] for v in store.knowledge_items.values() if v[-1].get('rule_id')}
    assert keys == {'cash_only_orders+review_credit_limit', 'cash_only_orders+payment_agreement_call+review_credit_limit'}


def test_churn_sees_related_cases_as_context(monkeypatch, scenarios):
    monkeypatch.setenv('AGENT_MAX_LLM_CALLS', '0')
    a, queries = deepcopy(scenarios['churning_customer'])
    store = Store(examples=False); store.simulated_date = a.simulated_date
    other = a.model_copy(update={'alert_id': 'REL-1', 'type': 'growing_arrears'}, deep=True)
    a.related = ['REL-1']; store.alerts.update({a.alert_id: a, 'REL-1': other})
    orq = Orchestrator(FakeClaude({}), store, lambda al, s: list(queries.values()))
    store.change_status(a.alert_id, AlertStatus.in_analysis, 'test'); orq.analyze(a.alert_id)
    p = store.packages[a.alert_id]
    names = {store.queries[i].name for i in store.contexts[p.analysis_id][0]['observations']}
    assert 'related_alerts' in names and p.related_alerts == ['REL-1']


def test_simulation_request_without_provider_does_not_stop_the_analysis():
    store = Store(); analysis = analysis_ok()
    analysis['simulation_request'] = {'scenario_id': 'S-1', 'as_of': str(store.alerts['A-0001'].simulated_date)}
    fake = FakeClaude({'LlmAnalysis': [analysis], 'StrategistDrafting': [drafting_ok()]})
    orq = Orchestrator(fake, store, _example(store))
    store.change_status('A-0001', AlertStatus.in_analysis, 'test'); orq.analyze('A-0001')
    p = store.packages['A-0001']
    assert p.stop_reason == 'decision_ready' and store.analyses[p.analysis_id]['budget']['simulations'] == 0
    assert any(e.data.get('simulation_unavailable') for e in store.event_log if e.type == 'agent_route')


def test_jev_flags_injected_policy_passages_without_choosing_actions():
    store = Store(); sent = []

    class Jev:
        def evaluate(self, state, questions):
            sent.append(questions)
            return {'model': 'jev-test', 'answers': {k: {'type': 'noul', 'noul': .9 if i == 0 else .1}
                                                     for i, k in enumerate(questions)}}
    fake = FakeClaude({'LlmAnalysis': [analysis_ok()], 'StrategistDrafting': [drafting_ok()]})
    orq = Orchestrator(fake, store, _example(store), jev=Jev())
    store.change_status('A-0001', AlertStatus.in_analysis, 'test'); orq.analyze('A-0001')
    p = store.packages['A-0001']
    assert len(sent) == 1 and all(k.startswith('injection:') for k in sent[0])
    flagged = [x.chunk_id for x in p.applicable_policy if x.flagged_suspicious]
    assert flagged == [next(iter(sent[0])).removeprefix('injection:')]
    assert p.stop_reason == 'decision_ready'


def test_scenario_without_computable_evidence_fails_explicitly():
    store = Store()

    def gone(a, s):
        raise ValueError('H3 no tiene ventas a 80 bajo la lista en los últimos 28 días')
    orq = Orchestrator(FakeClaude({}), store, gone)
    store.change_status('A-0001', AlertStatus.in_analysis, 'test'); orq.analyze('A-0001')
    assert store.alerts['A-0001'].status == 'error'
    assert [e.data['code'] for e in store.event_log if e.type == 'agent_error'][-1] == 'without_evidence'


def test_context_memory_is_stored_by_knowledge_version():
    from agents.context import stored_context
    store = Store()
    for _ in range(2):  # the second analysis retrieves what the first one left in canonical memory
        fake = FakeClaude({'LlmAnalysis': [analysis_ok()], 'StrategistDrafting': [drafting_ok()]})
        orq = Orchestrator(fake, store, _example(store))
        store.change_status('A-0001', AlertStatus.in_analysis, 'test'); orq.analyze('A-0001')
    p = store.packages['A-0001']; entry = store.contexts[p.analysis_id][0]
    assert entry['memory'] and all('item' not in m and m['knowledge_id'] and m['version'] for m in entry['memory'])
    restored = stored_context(store, p.analysis_id, 1)
    assert [(m.item.knowledge_id, m.item.version) for m in restored.memory] == \
        [(m['knowledge_id'], m['version']) for m in entry['memory']]


def test_stopped_package_mandatory_measure_can_be_approved_and_executed():
    store = Store(); a = analysis_ok(); a['contradictions'] = ['Dos fuentes discrepan sobre el saldo.']
    orq = Orchestrator(FakeClaude({'LlmAnalysis': [a]}), store, _example(store))
    store.change_status('A-0001', AlertStatus.in_analysis, 'test'); orq.analyze('A-0001')
    p = store.packages['A-0001']
    assert p.stop_reason == 'human_review_required' and orq.paused('A-0001')
    d = HumanDecision(decision='approve', option_id=p.recommended_option_id, action_id=p.recommended_option_id,
                      package_version=p.package_version, user='gerencia', role='management')
    orq.validate_decision('A-0001', d); store.decide('A-0001', d); orq.resume('A-0001', d)
    assert store.alerts['A-0001'].status == 'executed'
    assert list(store.sandbox) == [f'A-0001:{p.recommended_option_id}:v1']

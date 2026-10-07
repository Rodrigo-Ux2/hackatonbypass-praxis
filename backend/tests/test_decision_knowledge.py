"""Statistical eligibility, temporal retrieval and audited human review."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from contracts.agentic import KnowledgeItem, OutcomeEvent, Provenance
from core import app as api
from core.store import Store
from knowledge.decision_memory import MemoryKnowledgeRepository, evaluate, latest, process_pending, retrieve, wilson_lower

CREATED=date(2026,1,1)
NOW=date(2026,4,1)


def hypothesis(origin='operational', **changes):
    data=dict(knowledge_id='hypothesis',kind='inference',status='provisional',authority='hypothesis',
        claim='Tasa absoluta de recompra observada; sin atribución causal.',scenario='churning_customer',
        available_on=CREATED,valid_from=CREATED,rule_id='repurchase_7d',
        population={'scenario':'churning_customer','action_id':'diagnosis_contact','policy_version':'kit-3'},
        provenance=Provenance(origin=origin,environment_id='test'))
    return KnowledgeItem(**(data|changes))


def outcomes(total=30, positive=30, entities=10, origin='operational'):
    result=[]
    for i in range(total):
        execution=CREATED+timedelta(days=1+(i//entities)*8)
        result.append(OutcomeEvent(event_id=f'outcome-{i}',case_id=f'case-{i}',entity_id=f'customer-{i%entities}',
            scenario='churning_customer',action_id='diagnosis_contact',policy_version='kit-3',
            execution_date=execution,observed_on=execution+timedelta(days=7),horizon_days=7,
            metrics={'recompro':int(i<positive)},provenance=Provenance(origin=origin,environment_id='test')))
    return result


def test_wilson_uses_bilateral_95_not_raw_success_rate():
    assert wilson_lower(30,30)==pytest.approx(.8864866068)
    assert wilson_lower(21,30)<.70  # 70% observed does not demonstrate a lower bound of 70%.
    result=evaluate(hypothesis(),outcomes(),NOW)
    assert result.status=='validated' and result.authority=='validated'
    assert result.evaluation['cases']==30 and result.evaluation['entities']==10
    assert result.expires_on==NOW+timedelta(days=90)


@pytest.mark.parametrize('origin',['fixture','simulation','synthetic_kit'])
def test_demo_would_promote_never_creates_operational_knowledge(origin):
    result=evaluate(hypothesis(origin),outcomes(origin=origin),NOW)
    assert result.evaluation['would_promote'] and result.status=='provisional'
    assert not evaluate(hypothesis(),outcomes(origin=origin),NOW).evaluation['would_promote']
    assert evaluate(hypothesis(),outcomes(origin=origin),NOW).evaluation['cases']==0


@pytest.mark.parametrize('total,entities',[(29,10),(30,9),(0,10)])
def test_legitimate_lack_of_sample_never_reduces_minimum(total,entities):
    r=evaluate(hypothesis(),outcomes(total,total,entities),NOW)
    assert r.status=='provisional' and not r.evaluation['would_promote']


def test_fixed_population_later_cases_dedup_and_overlaps():
    samples=outcomes()
    samples+=[samples[0].model_copy(update={'event_id':'duplicate'})]
    samples+=[samples[0].model_copy(update={'event_id':'overlap','case_id':'newcase'})]
    for field,value in [('action_id','other'),('policy_version','other'),('scenario','other'),
                        ('horizon_days',30),('observed_on',NOW+timedelta(days=1)),('execution_date',CREATED)]:
        samples.append(samples[1].model_copy(update={'event_id':field,'case_id':field,field:value}))
    assert evaluate(hypothesis(),samples,NOW).evaluation['cases']==30


@pytest.mark.parametrize('positive,status',[(26,'validated'),(25,'review_pending'),(24,'provisional')])
def test_promotion_hysteresis(positive,status):
    result=evaluate(hypothesis(status='validated',authority='validated'),outcomes(30,positive),NOW)
    assert result.status==status
    if status!='validated': assert result.authority=='hypothesis'


def test_invalid_or_comparative_rules_suspend_immediately():
    assert evaluate(hypothesis(rule_id='relative_lift'),outcomes(),NOW).status=='suspended'
    assert evaluate(hypothesis(evaluation={'rule_version':'obsolete'}),outcomes(),NOW).status=='suspended'
    assert evaluate(hypothesis(population={'causal_effect':'yes'}),outcomes(),NOW).status=='suspended'
    samples=outcomes();samples[0].metrics['recompro']=2
    assert evaluate(hypothesis(),samples,NOW).status=='suspended'
    assert evaluate(hypothesis(scenario='stockout_stock'),outcomes(),NOW).status=='suspended'


def test_recovery_rule_is_absolute_and_has_90_percent_boundary():
    h=hypothesis(scenario='overdue_receivables',rule_id='recovery_90pct_7d',
        population={'scenario':'overdue_receivables','action_id':'cash_only_orders','policy_version':'kit-3'})
    samples=[o.model_copy(update={'scenario':'overdue_receivables','action_id':'cash_only_orders',
        'metrics':{'pct_recovered':90}}) for o in outcomes()]
    assert evaluate(h,samples,NOW).status=='validated'
    for o in samples:o.metrics['pct_recovered']=89.9
    assert evaluate(h,samples,NOW).evaluation['positive']==0


def test_shared_retrieval_filters_authority_cutoff_run_and_expiry_and_keeps_contradictions():
    repo=MemoryKnowledgeRepository()
    for ident,changes in [('matching',{'entity_id':'C1','case_id':'case'}),
        ('contradiction',{'contradicts':['matching']}),('future',{'available_on':NOW+timedelta(days=1)}),
        ('expired',{'expires_on':NOW}),('suspended',{'status':'suspended'}),
        ('other-run',{'provenance':Provenance(origin='fixture',environment_id='other')}),
        ('bad-authority',{'status':'provisional','authority':'validated'}),
        ('wrong-domain',{'scenario':'stockout_stock'})]:
        repo.append(hypothesis(knowledge_id=ident,**changes))
    r=retrieve(repo,scenario='churning_customer',entity_id='C1',case_id='case',as_of=NOW,environment_id='test')
    assert {x.item.knowledge_id for x in r}=={'matching','contradiction'}
    assert not retrieve(repo,scenario='churning_customer',entity_id='C1',case_id='case',as_of=NOW,
                        environment_id='test',max_tokens=1)
    new=hypothesis(knowledge_id='matching',version=2,status='suspended',available_on=NOW)
    repo.append(new)
    assert latest(repo,NOW-timedelta(days=1),'test')['matching'].version==1
    assert latest(repo,NOW,'test')['matching'].version==2
    with pytest.raises(ValueError,match='obsoleta'):repo.append(new)


def test_validation_expiry_is_not_renewed_by_reading_without_new_results():
    store=Store(examples=False);store.environment_id='test';store.simulated_date=NOW
    item=evaluate(hypothesis(),outcomes(),CREATED+timedelta(days=32))
    repo=MemoryKnowledgeRepository(store.knowledge_items);repo.append(item)
    for o in outcomes():
        repo.append(hypothesis(knowledge_id=o.event_id,kind='outcome',status='observed',authority='observed',
            payload=o.model_dump(mode='json'),rule_id=None))
    process_pending(store)
    assert latest(repo,NOW,'test')['hypothesis'].version==1
    store.simulated_date=item.expires_on
    process_pending(store)
    assert latest(repo,store.simulated_date,'test')['hypothesis'].status=='review_pending'
    assert len(store.knowledge_items['hypothesis'])==2


def test_review_requires_management_version_evidence_and_audits_rejections(monkeypatch):
    store=Store();store.environment_id='test';store.simulated_date=NOW
    MemoryKnowledgeRepository(store.knowledge_items).append(hypothesis(rule_id=None))
    store.queries['Q-0001'].cutoff_date=CREATED
    monkeypatch.setattr(api,'store',store);client=TestClient(api.app)
    review={'user':'director','role':'commercial','version':1,'decision':'validate',
        'reason':'Observaciones revisadas con evidencia independiente.','evidence_refs':['Q-0001']}
    assert client.post('/knowledge/hypothesis/review',json={**review,'reason':''}).status_code==422
    assert client.post('/knowledge/hypothesis/review',json=review).status_code==403
    review['role']='management';review['version']=2
    assert client.post('/knowledge/hypothesis/review',json=review).status_code==409
    review['version']=1;review['evidence_refs']=['absent']
    assert client.post('/knowledge/hypothesis/review',json=review).status_code==422
    review['evidence_refs']=['Q-0001']
    r=client.post('/knowledge/hypothesis/review',json=review)
    assert r.status_code==200 and r.json()['version']==2 and r.json()['status']=='validated'
    assert client.get('/knowledge/hypothesis').json()['evaluation']['human_review']['user']=='director'
    assert len([e for e in store.event_log if e.type=='knowledge_review_rejected'])==4
    assert store.integrates_log()


def test_corrected_results_demote_even_when_event_ids_are_unchanged():
    store=Store(examples=False);store.environment_id='test';store.simulated_date=NOW
    repo=MemoryKnowledgeRepository(store.knowledge_items)
    repo.append(evaluate(hypothesis(),outcomes(),NOW))
    for o in outcomes(30,20):
        repo.append(hypothesis(knowledge_id=o.event_id,kind='outcome',status='observed',authority='observed',
            payload=o.model_dump(mode='json'),rule_id=None))
    process_pending(store)
    corrected=latest(repo,NOW,'test')['hypothesis']
    assert corrected.version==2 and corrected.status=='provisional'
    assert corrected.evaluation['positive']==20

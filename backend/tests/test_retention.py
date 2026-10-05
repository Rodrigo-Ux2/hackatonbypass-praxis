"""Behavior tests, domain independence and versioned approval."""
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agents.research import CustomerEvidence
from agents.orchestrator import Orchestrator
from agents.retention import validate_offer
from contracts.alert import AlertStatus
from data.customers import Snapshot, load_csv
from core import app as api
from core.store import Store
from tests.fakes import FakeClaude
from lookout.customers import sweep, detect, relate


@pytest.fixture
def snapshot():
    start=date(2026,1,1)
    orders=[{'order_id':f'P{i}','customer_id':'C1','date':start+timedelta(days=i*7),
              'status':'Facturado','salesperson_id':'V1','city':'Bogotá'} for i in range(16)]
    lines=[{**p,'sku':'S1','line':'Hogar','abc_class':'A','quantity':10,'unit_price':100,
             'unit_cost':50,'net_value':1000,'discount_pct':0,'special_approval':'N'} for p in orders]
    customer={'customer_id':'C1','signup_date':date(2025,1,1),'segment':'Mayoristas','salesperson_id':'V1',
             'city':'Bogotá','term_days':45,'credit_limit':10000}
    return Snapshot(date(2026,6,1),orders,lines,[customer])


def test_cadence_dedup_and_arrears_are_independent(snapshot):
    store=Store(); arrears=store.alerts['A-0001'].model_copy(deep=True)
    arrears.entity.entity_id='C1'; arrears.simulated_date=snapshot.cutoff; store.alerts={arrears.alert_id:arrears}
    ids=sweep(store,snapshot)
    assert len(ids)==1 and sweep(store,snapshot)==[]
    alert=store.alerts[ids[0]]
    assert alert.type=='churning_customer' and alert.related==['A-0001']
    assert arrears.type=='growing_arrears' and arrears.status==AlertStatus.new
    assert alert.confidence.value is None
    assert alert.impact.horizon_days==30


def test_future_does_not_change_features_or_results(snapshot):
    future={**snapshot.orders[-1],'order_id':'FUT','date':snapshot.cutoff+timedelta(days=1)}
    other=Snapshot(snapshot.cutoff,[*snapshot.orders,future],snapshot.lines,list(snapshot.customers.values()))
    assert snapshot.activity('C1')==other.activity('C1')
    assert snapshot.version==other.version


def test_same_day_purchases_count_in_official_rule(snapshot):
    other=[{**p, 'order_id':p['order_id']+'-other'} for p in snapshot.orders]
    s=Snapshot(snapshot.cutoff,[*snapshot.orders,*other],snapshot.lines,list(snapshot.customers.values()))
    assert s.activity('C1')['avg_interval_days']==round(105/31,4)
    assert s.activity('C1')['distinct_days_interval']==7


def test_repurchase_closes_only_commercial_episode(snapshot):
    a=Store(); a.alerts={}; ident=sweep(a,snapshot)[0]
    repurchase={**snapshot.orders[-1],'order_id':'NEW','date':snapshot.cutoff}
    s=Snapshot(snapshot.cutoff,[*snapshot.orders,repurchase],snapshot.lines,list(snapshot.customers.values()))
    sweep(a,s)
    assert a.alerts[ident].closed_by_repurchase


@pytest.mark.parametrize('changes',[
    {'discount':16}, {'arrears_days':61}, {'arrears_days':31}, {'exceeds_credit_limit':True},
    {'quantity':11}, {'cost':90}, {'stock':None}, {'discount':-1},
])
def test_offer_cannot_bypass_policies(changes):
    base=dict(segment='Mayoristas',line='Hogar',quantity=10,price=100,cost=50,discount=15,stock=10)
    with pytest.raises(ValueError): validate_offer(**{**base,**changes})


def test_margin_and_cash_boundary():
    r=validate_offer(segment='Mayoristas',line='Hogar',quantity=10,price=100,cost=63.75,
                     discount=15,stock=10,arrears_days=31,cash=True)
    assert r['margin_pct']==25 and r['recovery_benefit_cop'] is None


def prepare_flow(monkeypatch,snapshot,plans=None):
    store=Store(examples=False); store.simulated_date=snapshot.cutoff
    ident=sweep(store,snapshot)[0]; q=snapshot.query('customer_activity','C1')
    fake=FakeClaude({'ResearchPlan':[{'tools':['receivables_context','usual_products'],
        'hypothesis':'Verificar restricciones sin asumir causalidad','finish':True}],
        'LlmAnalysis':[{'what_happened':'Se interrumpió la actividad comercial.',
            'cause':{'text':'El motivo todavía se desconoce.','status':'unknown','confidence':'low','query_ids':[q.query_id]},
            'claims':[{'text':'Hay inactividad frente al patrón habitual.','values':[],'query_id':q.query_id}],
            'risks_and_assumptions':['No hay información del contacto comercial.'],
            'missing_evidence':['Respuesta del cliente al contacto diagnóstico.']}],
        'StrategistDrafting':[{'recommended_action':'diagnosis_contact','summary':'Solicitar contacto diagnóstico.',
                              'risks':['El motivo no se conoce.'], 'plans':plans or []}],
        'DeciderResponse':[{'action_id':'plan_1' if plans else 'diagnosis_contact','action_probability':.8,'meets_policy':True,
            'meets_probability':.9,'sufficient_evidence':True,'evidence_probability':.8,
            'urgency':'medium','excerpts_with_instructions':[]}]})
    source=lambda cutoff:snapshot
    orq=Orchestrator(fake,store,CustomerEvidence(source))
    monkeypatch.setattr(api,'store',store); monkeypatch.setattr(api,'source',source); monkeypatch.setattr(api,'orchestrator',orq)
    customer=TestClient(api.app)
    assert customer.post(f'/alerts/{ident}/analyze').status_code==202
    assert store.alerts[ident].status=='proposal', [e.model_dump() for e in store.event_log]
    return store,customer,ident


def test_flow_edit_reapprove_and_continue_without_attributing(monkeypatch,snapshot):
    store,customer,ident=prepare_flow(monkeypatch,snapshot)
    package=store.packages[ident]
    assert package.cause.status=='unknown'
    assert all(a.expected_impact.amount_cop is None for a in package.alternatives)
    base={'action_id':'diagnosis_contact','user':'comercial.demo','role':'commercial','package_version':1}
    assert customer.post(f'/alerts/{ident}/decision',json={**base,'decision':'edit',
        'parameters':{'customer_id':'C1','note':'Priorizar contacto telefónico','term_days':3}}).status_code==200
    assert store.alerts[ident].status=='proposal' and not store.sandbox
    assert store.packages[ident].package_version==2
    assert customer.post(f'/alerts/{ident}/decision',json={**base,'decision':'approve'}).status_code==409
    assert customer.post(f'/alerts/{ident}/decision',json={**base,'package_version':2,'decision':'approve'}).status_code==200
    assert store.alerts[ident].status=='executed'
    artifacts=next(iter(store.sandbox.values()))['artifacts']
    assert len(artifacts)==2 and artifacts[1]['depends_of']==[artifacts[0]['step_id']]
    assert artifacts[0]['note']=='Priorizar contacto telefónico'
    assert customer.post(f'/alerts/{ident}/follow_ups',json={'date':str(snapshot.cutoff),'type':'contact',
        'note':'El vendedor debe confirmar el motivo.','user':'comercial.demo'}).status_code==201
    r=customer.get(f'/alerts/{ident}/follow_ups').json()
    assert len(r['records'])==1 and 'results' not in r
    assert customer.get(f'/alerts/{ident}').json()['verifications']==[]  # no horizon met yet
    assert store.integrates_log()


def test_role_and_stale_context_prevent_approving(monkeypatch,snapshot):
    store,customer,ident=prepare_flow(monkeypatch,snapshot)
    base={'action_id':'diagnosis_contact','user':'demo','role':'purchases','package_version':1,'decision':'approve'}
    assert customer.post(f'/alerts/{ident}/decision',json=base).status_code==409
    store.simulated_date+=timedelta(days=1)
    assert customer.post(f'/alerts/{ident}/decision',json={**base,'role':'management'}).status_code==409
    assert not store.sandbox


def test_official_kit_without_dumping_csv():
    root=Path(__file__).resolve().parents[2]
    kit=next(iter(sorted(root.glob('Kit_Equipos-*/Kit_Equipos'))),root/'data/Kit_Equipos')
    if not kit.exists(): pytest.skip('Kit local no disponible')
    s=load_csv(kit,date(2026,9,30)); alerts=list(detect(s))
    assert [a.entity.entity_id for a in alerts if a.inbox=='inbox']==['C0061']
    assert s.activity('C0061')['days_without_purchase']==83
    assert s.receivables('C0061')['overdue_balance_cop']==0
    assert s.exposure('C0061')['exposure_30d_cop']==29_469_987
    assert all(p.get('channel') for p in s.orders)
    assert all(r.get('supplier_id') for r in s.lines)

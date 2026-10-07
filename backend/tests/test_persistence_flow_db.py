"""Real restart with PostgreSQL; it creates and drops its own disposable database."""
import os
import uuid
from pathlib import Path

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from langgraph.checkpoint.postgres import PostgresSaver

from agents.orchestrator import Orchestrator
from contracts.package import HumanDecision
from core.store import Store
from core.jobs import process_one
from tests.fakes import FakeClaude, script_ok

ADMIN = os.getenv('TEST_APP_ADMIN_URL')
pytestmark = [pytest.mark.db, pytest.mark.skipif(not ADMIN, reason='Falta TEST_APP_ADMIN_URL para crear una base aislada')]


@pytest.fixture
def isolated_base():
    name = 'centinela_test_' + uuid.uuid4().hex
    with psycopg.connect(ADMIN, autocommit=True) as admin:
        admin.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(name)))
        url = make_conninfo(ADMIN, dbname=name)
        try:
            with psycopg.connect(url, autocommit=True, row_factory=dict_row, prepare_threshold=0) as c:
                c.execute((Path(__file__).resolve().parents[2]/'infra/db/04_plataforma.sql').read_text(encoding='utf-8'), prepare=False)
                c.execute('SET search_path TO centinela_app')
                PostgresSaver(c).setup()
            yield url
        finally:
            # Each Warehouse keeps its connection open: FORCE closes it when dropping the database.
            admin.execute(sql.SQL('DROP DATABASE {} WITH (FORCE)').format(sql.Identifier(name)))


def evidence(a):
    return lambda alert, scenario: [a.queries[q] for q in ('Q-0001','Q-0002','Q-0003')]


def test_restart_while_paused_and_with_pending_decision_does_not_duplicate(isolated_base):
    url=isolated_base
    store=Store(url)
    with store.transaction():
        store.change_status('A-0001','in_analysis','test')
        job=store.enqueue('analyze','A-0001')
    class NoTransaction(FakeClaude):
        def structured(self, **kw):
            assert not getattr(store._local,'active',False), 'No conservar transacciones durante llamadas al modelo'
            return super().structured(**kw)
    with psycopg.connect(url,autocommit=True,row_factory=dict_row,prepare_threshold=0) as c:
        c.execute('SET search_path TO centinela_app')
        orq=Orchestrator(NoTransaction(script_ok()),store,evidence(store),checkpointer=PostgresSaver(c))
        assert process_one(store,orq)
        assert orq.paused('A-0001')
    store=Store(url)  # New logical process: no memory of the previous graph.
    assert store.jobs[job]['status']=='completed'
    with psycopg.connect(url,autocommit=True,row_factory=dict_row,prepare_threshold=0) as c:
        c.execute('SET search_path TO centinela_app')
        orq=Orchestrator(FakeClaude({}),store,evidence(store),checkpointer=PostgresSaver(c))
        assert orq.paused('A-0001')
        decision=HumanDecision(decision='approve',option_id='required__cash_only_orders__review_credit_limit',user='cfo.demo',role='management',package_version=1)
        with store.transaction():
            orq.validate_decision('A-0001',decision)
            store.decide('A-0001',decision)
            store.enqueue('resume','A-0001',decision.model_dump(mode='json'))
    store=Store(url)
    with psycopg.connect(url,autocommit=True,row_factory=dict_row,prepare_threshold=0) as c:
        c.execute('SET search_path TO centinela_app')
        orq=Orchestrator(FakeClaude({}),store,evidence(store),checkpointer=PostgresSaver(c))
        assert process_one(store,orq)
        assert not process_one(store,orq)
    store=Store(url)
    assert store.alerts['A-0001'].status=='executed'
    assert len(store.sandbox)==1 and len(store.decisions)==1
    assert store.integrates_log()
    with store.transaction():
        store.restart(None)
    new=Store(url)
    assert new.integrates_log() and any(e.type=='human_decision' for e in new.event_log)
    with psycopg.connect(url) as c:
        assert c.execute('SELECT count(*) FROM centinela_app.simulaciones').fetchone()[0]==1


def test_interrupted_lease_and_rollback_keep_work(isolated_base):
    store=Store(isolated_base)
    with store.transaction():
        store.change_status('A-0001','in_analysis','test')
        ident=store.enqueue('analyze','A-0001')
        store.jobs[ident].update(status='executing',lease_until='2020-01-01T00:00:00+00:00',attempts=1)
    new=Store(isolated_base)
    orq=Orchestrator(FakeClaude(script_ok()),new,evidence(new))
    assert process_one(new,orq)
    assert new.jobs[ident]['attempts']==2 and new.alerts['A-0001'].status=='proposal'
    with pytest.raises(RuntimeError), new.transaction():
        new.record('not_must_guardarse',None,{})
        raise RuntimeError('fallo antes de commit')
    assert not any(e.type=='not_must_guardarse' for e in Store(isolated_base).event_log)


def _version(url):
    with psycopg.connect(url) as c:
        return c.execute('SELECT actualizado_en FROM centinela_app.estado WHERE id=1').fetchone()[0]


def test_two_processes_share_state_and_reading_does_not_rewrite(isolated_base):
    a, b = Store(isolated_base), Store(isolated_base)
    version = _version(isolated_base)
    with a.transaction():
        assert a.alerts['A-0001'].status == 'new'
    assert _version(isolated_base) == version  # read-only: no new state or audit
    with b.transaction():
        b.change_status('A-0001', 'in_analysis', 'other_process')
    with a.transaction():  # it was not written by it: the version changed and it reads again
        assert a.alerts['A-0001'].status == 'in_analysis'
        a.record('from_to', None, {})
    with b.transaction():
        assert b.event_log[-1].type == 'from_to' and b.integrates_log()
    with psycopg.connect(isolated_base) as c:
        assert c.execute('SELECT count(*) FROM centinela_app.auditoria').fetchone()[0] == len(b.event_log)


def test_tampered_audit_is_rejected_and_state_does_not_change(isolated_base):
    store = Store(isolated_base)
    with store.transaction():
        store.record('original', None, {})
    with psycopg.connect(isolated_base) as c:
        c.execute("UPDATE centinela_app.auditoria SET huella='alterada' WHERE secuencia=1")
    with pytest.raises(ValueError, match='auditoría'), store.transaction():
        store.record('later', None, {})
    assert [e.type for e in Store(isolated_base).event_log] == ['original']


def test_reconnects_if_the_database_closes_the_connection(isolated_base):
    store = Store(isolated_base)
    pid = store._repository._connection.info.backend_pid
    with psycopg.connect(isolated_base, autocommit=True) as c:
        c.execute('SELECT pg_terminate_backend(%s)', (pid,))
    with store.transaction():
        store.record('after_reconectar', None, {})
    assert store._repository._connection.info.backend_pid != pid
    assert Store(isolated_base).event_log[-1].type == 'after_reconectar'


def test_v2_pending_migration_preserves_history_and_invalidates_checkpoints_once(isolated_base):
    from tests.conftest import PACKAGE_A0001
    from contracts.package import DecisionPackage
    from psycopg.types.json import Jsonb
    import json
    store=Store(isolated_base)
    with store.transaction():
        store.packages['A-0001']=DecisionPackage.model_validate(json.loads(PACKAGE_A0001.read_text()))
        store.change_status('A-0001','in_analysis','legacy')
        store.change_status('A-0001','proposal','legacy')
        store.change_status('A-0003','in_analysis','legacy')  # no package/checkpoint yet
        store.threads['A-0001']='old-checkpoint'
        store.enqueue('analyze','A-0001')
        store.record('legacy_history',None,{'preserve':True})
    state=store._snapshot();state.pop('agent_schema_version')
    with psycopg.connect(isolated_base) as c:
        c.execute('UPDATE centinela_app.estado SET contenido=%s, actualizado_en=clock_timestamp() WHERE id=1',(Jsonb(state),))
    migrated=Store(isolated_base)
    assert migrated.agent_schema_version==3 and not migrated.threads
    assert migrated.alerts['A-0001'].status=='error' and migrated.alerts['A-0003'].status=='error'
    assert migrated.packages['A-0001'].requires_reanalysis
    assert all(o.decision_type=='ACT' for o in migrated.packages['A-0001'].options)
    assert all(j['status']=='cancelled' for j in migrated.jobs.values())
    again=Store(isolated_base)
    assert len([e for e in again.event_log if e.type=='agent_schema_migrated'])==1
    assert any(e.type=='legacy_history' for e in again.event_log) and again.integrates_log()


def test_postgres_knowledge_versions_filter_like_memory_and_review_audit_persists(isolated_base,monkeypatch):
    from fastapi.testclient import TestClient
    from core import app as api
    from knowledge.decision_memory import repository,retrieve
    from tests.test_decision_knowledge import hypothesis,NOW
    store=Store(isolated_base)
    with store.transaction():
        store.environment_id='test';store.simulated_date=NOW
        store.queries['Q-0001'].cutoff_date=NOW
        repository(store).append(hypothesis(rule_id=None))
    other=Store(isolated_base)
    assert retrieve(repository(other),scenario='churning_customer',entity_id='C1',case_id='test',as_of=NOW,
                    environment_id='test')[0].item.version==1
    monkeypatch.setattr(api,'store',other);client=TestClient(api.app)
    review={'user':'manager','role':'commercial','version':1,'decision':'validate',
        'reason':'Evidencia revisada de resultados existentes.','evidence_refs':['Q-0001']}
    assert client.post('/knowledge/hypothesis/review',json=review).status_code==403
    review['role']='management'
    assert client.post('/knowledge/hypothesis/review',json=review).status_code==200
    final=Store(isolated_base)
    assert len(final.knowledge_items['hypothesis'])==2
    assert {'knowledge_reviewed','knowledge_review_rejected'}<={e.type for e in final.event_log}
    assert final.integrates_log()


def test_retry_keeps_consumed_budget_and_context_after_postgres_restart(isolated_base,monkeypatch):
    from agents.errors import AgentFailure
    monkeypatch.setenv('AGENT_MAX_LLM_CALLS','1')
    store=Store(isolated_base)
    with store.transaction():store.change_status('A-0001','in_analysis','test')
    with psycopg.connect(isolated_base,autocommit=True,row_factory=dict_row,prepare_threshold=0) as c:
        c.execute('SET search_path TO centinela_app')
        orq=Orchestrator(FakeClaude({'LlmAnalysis':[AgentFailure('model_unavailable','offline')]}),
            store,evidence(store),checkpointer=PostgresSaver(c))
        orq.analyze('A-0001')
    ident=store.threads['A-0001'];revisions=store.contexts[ident]
    new=Store(isolated_base);fake=FakeClaude({})
    with psycopg.connect(isolated_base,autocommit=True,row_factory=dict_row,prepare_threshold=0) as c:
        c.execute('SET search_path TO centinela_app')
        orq=Orchestrator(fake,new,evidence(new),checkpointer=PostgresSaver(c))
        orq.analyze('A-0001',retry=True)
    final=Store(isolated_base)
    assert final.threads['A-0001']==ident and final.contexts[ident]==revisions
    assert final.analyses[ident]['budget']['llm_calls']==1 and not fake.calls
    assert final.packages['A-0001'].stop_reason=='budget_exhausted'

"""Orchestrator: triggers and resumes each alert's graph and turns every failure into a state of the contract."""

import logging
import os
import uuid
from collections.abc import Callable
from typing import Any

import psycopg
from langgraph.types import Command

from agents import executor
from agents.queries import connect
from agents.errors import AgentFailure
from agents.scenarios import SCENARIOS, Scenario
from agents.graph import Dependencies, create_graph
from agents.environment import GRAPH_VERSION, revalidate
from agents.runtime import new_budget, rebase
from agents.models import ClaudeAnthropic, ClaudeClient
from agents.jev import JevClient
from agents.research import CustomerEvidence
from data.customers import configured_source
from contracts.alert import Alert, AlertStatus
from contracts.query import RecordedQuery
from contracts.package import HumanDecision, DecisionType
from core.store import Store

log = logging.getLogger("centinela.orquestador")
Evidence = Callable[[Alert, Scenario], list[RecordedQuery]]


def postgres_evidence(url: str) -> Evidence:
    def evidence(alert: Alert, scenario: Scenario) -> list[RecordedQuery]:
        try:
            with connect(url) as connection:
                return scenario.queries(connection, alert)
        except psycopg.Error as error:
            raise AgentFailure("data_unavailable",
                              f"No se pudo consultar la base de datos ({error.__class__.__name__})") from error
    def recheck(alert, scenario, dependencies=()):
        from agents.decision_catalog import RECEIVABLES
        from agents.scenarios import receivables_observations
        with connect(url) as connection:
            optional = any(d.name.startswith('ml_') for d in dependencies)
            return (receivables_observations(connection, alert) if str(alert.type) in RECEIVABLES and not optional
                    else scenario.queries(connection, alert))
    evidence.revalidate = recheck
    return evidence


class Orchestrator:
    def __init__(self, claude: ClaudeClient, store: Store, evidence: Evidence, jev=None, checkpointer=None,
                 simulator=None, signal_provider=None, evaluation=False) -> None:
        self._store = store
        self._evidence = evidence
        self._dependencies = Dependencies(claude=claude, store=store, evidence=evidence,
            jev=jev, checkpointer=checkpointer, simulator=simulator, signal_provider=signal_provider, evaluation=evaluation)
        self._graph = create_graph(self._dependencies)

    @property
    def _threads(self):
        return self._store.threads

    def supports(self, alert: Alert) -> bool:
        return alert.type in SCENARIOS

    def analyze(self, alert_id: str, retry=False) -> None:
        with self._store.transaction():
            existing = self._threads.get(alert_id)
            if retry and existing and existing in self._store.analyses:
                thread = existing
                self._store.alerts[alert_id].status = AlertStatus.in_analysis
                rebase(self._store.analyses[thread])
            else:
                thread = f"{alert_id}-{uuid.uuid4().hex[:12]}"
                self._threads[alert_id] = thread
                self._store.analyses[thread] = {'alert_id': alert_id, 'graph_version': GRAPH_VERSION,
                    'budget': new_budget().model_dump(mode='json'),
                    'questions': self._store.review_schedule.get(alert_id, {}).get('questions', [])}
                self._store.alerts[alert_id].simulated_date = self._store.simulated_date
        checkpoint = self._graph.get_state(self._config(thread))
        self._run(alert_id, None if retry and checkpoint.values else {"alert_id": alert_id, "thread": thread})

    def paused(self, alert_id: str) -> bool:
        thread = self._threads.get(alert_id)
        return thread is not None and self._graph.get_state(self._config(thread)).next == ("approval",)

    def validate_decision(self, alert_id: str, decision: HumanDecision) -> None:
        package = self._store.packages[alert_id]
        if decision.package_version != package.package_version:
            raise executor.ActionNotAllowed('Revise y apruebe la versión vigente del paquete')
        if decision.decision in (DecisionType.reject, DecisionType.request_more_analysis):
            return
        option = next((o for o in package.options if o.option_id == (decision.option_id or decision.action_id)), None)
        if option is None:
            raise executor.ActionNotAllowed('La opción no pertenece al paquete')
        if decision.decision == DecisionType.approve and decision.parameters is not None and decision.parameters != option.parameters:
            raise executor.ActionNotAllowed('Guarde los cambios como una nueva versión antes de aprobar')
        revalidate(self._dependencies, self._store.alerts[alert_id], package, option, decision.role)

    def resume(self, alert_id: str, decision: HumanDecision) -> None:
        self._run(alert_id, Command(resume=decision.model_dump(mode="json")))

    def restart(self) -> None:
        self._threads.clear()

    @staticmethod
    def _config(thread: str) -> dict[str, Any]:
        return {"configurable": {"thread_id": thread}, "recursion_limit": 100}

    def _run(self, alert_id: str, input: Any) -> None:
        thread=self._threads[alert_id]
        try:
            self._graph.invoke(input, self._config(thread))
        except AgentFailure as failure:
            if self._threads.get(alert_id)==thread:
                self._fail(alert_id, failure.code, failure.message)
        except Exception as error:  # never swallowed: it stays in state, event log and log
            log.exception("Fallo inesperado del grafo de %s", alert_id)
            if self._threads.get(alert_id)==thread:
                self._fail(alert_id, "internal_error", repr(error))

    def _fail(self, alert_id: str, code: str, message: str) -> None:
        with self._store.transaction():
            self._store.record("agent_error", alert_id, {"code": code, "message": message})
            self._store.change_status(alert_id, AlertStatus.error, "orchestrator")


def create_orchestrator(store: Store) -> Orchestrator | None:
    """Without a Claude key or without a database there is no orchestrator; the API answers 503 when an analysis is requested."""
    url = os.environ.get("DATABASE_URL")
    source=configured_source()
    if not os.environ.get("ANTHROPIC_API_KEY") or source is None:
        return None
    saver=None
    if os.getenv('APP_DATABASE_URL'):
        from langgraph.checkpoint.postgres import PostgresSaver
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool
        pool=ConnectionPool(os.environ['APP_DATABASE_URL'],min_size=1,max_size=3,
            kwargs={'autocommit':True,'prepare_threshold':0,'row_factory':dict_row,'options':'-c search_path=centinela_app'})
        saver=PostgresSaver(pool)
    return Orchestrator(ClaudeAnthropic(record_use=store.record_ai_use), store,
        CustomerEvidence(source,postgres_evidence(url) if url else None),
        jev=JevClient(record_use=store.record_ai_use),checkpointer=saver)

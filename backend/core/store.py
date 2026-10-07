"""In-memory state of the API while there is no application database.

ponytail: everything lives in memory and is lost on restart; Platform replaces it with Postgres
(alerts, event log, memory, sandbox and the LangGraph checkpointer) in a single change.
"""

import asyncio
import hashlib
import json
import logging
import os
import re
import threading
import uuid
from collections.abc import Callable
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import psycopg

from adapters import app_state
from adapters.vocabulary import spanish
from contracts.alert import Alert, StatusChange, AlertStatus, Severity, AlertType, valid_transition
from contracts.api import LogEvent, FollowUpResult, ResultVerification
from contracts.query import RecordedQuery
from contracts.package import HumanDecision, DecisionPackage, PreviousRejection, DecisionType
from contracts.follow_up import FollowUp
from core.persistence import PostgresRepository, serializable
from lookout.detection import Detection
from lookout.results import HORIZONS, Review

log = logging.getLogger(__name__)

Monitor = Callable[[Alert, date, int], Review | None]

# CENTINELA_DATOS_EJEMPLO loads another file with the same format (e.g. tools/generate_prices_data.py).
# It is different from CENTINELA_DATOS, which chooses the source (postgres or csv).
EXAMPLE_DATA = Path(os.environ.get("CENTINELA_DATOS_EJEMPLO") or Path(__file__).with_name("example_data.json"))
START_DATE = date(2025, 10, 1)
END_DATE = date(2026, 9, 30)
INITIAL_FINGERPRINT = "0" * 64
# A recorded NO_ACTION no longer covers its cause: related detections get their own alert instead of being suppressed.
CLOSED = frozenset({AlertStatus.rejected, AlertStatus.resolved, AlertStatus.unresolved,
                      AlertStatus.insufficient_evidence, AlertStatus.decision_recorded})
SEVERITY = [Severity.low, Severity.medium, Severity.high, Severity.critical]


class InvalidTransition(Exception):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _fingerprint(previous: str, body: dict[str, Any]) -> str:
    return hashlib.sha256((previous + json.dumps(body, sort_keys=True, default=str)).encode()).hexdigest()


class Store:
    def __init__(self, app_url: str | None = None, examples: bool = True) -> None:
        # The graph runs on another thread: the lock protects states and the fingerprint chain.
        self._lock = threading.RLock()
        self._subscribers: dict[asyncio.Queue, asyncio.AbstractEventLoop] = {}
        self._repository = PostgresRepository(app_url) if app_url else None
        self._local = threading.local()
        # State and version (updated_at) that memory shares with the database after the last transaction.
        self._synced: dict[str, Any] | None = None
        self._version: datetime | None = None
        self.examples = examples
        self._load()
        with self.transaction():
            pass

    def _load(self) -> None:
        raw = json.loads(EXAMPLE_DATA.read_text(encoding="utf-8"))
        self.alerts = {a["alert_id"]: Alert.model_validate(a) for a in raw["alerts"]}
        self.packages = {p["alert_id"]: DecisionPackage.model_validate(p) for p in raw["packages"]}
        self.queries = {c["query_id"]: RecordedQuery.model_validate(c) for c in raw["queries"]}
        self.simulated_date = date.fromisoformat(raw["cutoff_date"])
        self.event_log: list[LogEvent] = []
        # Decision memory: rejection reasons per "type:entity".
        self.memory: dict[str, list[PreviousRejection]] = {}
        # Actions executed in sandbox, per idempotency key "alert:action".
        self.sandbox: dict[str, dict[str, Any]] = {}
        # Commercial follow-up recorded by users (contacts, observations, results).
        self.follow_ups: dict[str, list[FollowUp]] = {}
        # Result verifications per alert: they are also the result labels for learning.
        self.verifications: dict[str, list[ResultVerification]] = {}
        # Causes (type, key) that were merged into another alert: they count as already alerted.
        self.merged: set[tuple[AlertType, str]] = set()
        self.decisions: list[dict[str, Any]] = []
        self.threads: dict[str, str] = {}
        self.jobs: dict[str, dict[str, Any]] = {}
        self.agent_schema_version = 3
        self.environment_id = uuid.uuid4().hex
        from contracts.agentic import Provenance
        self.source_origin = Provenance(origin=os.getenv('AGENT_DATA_ORIGIN','synthetic_kit'),
                                         environment_id=self.environment_id).origin
        self.analyses: dict[str, dict[str, Any]] = {}
        self.contexts: dict[str, list[dict[str, Any]]] = {}
        # Policy sets referenced by context revisions, keyed by their digest.
        self.policy_sets: dict[str, list[dict[str, Any]]] = {}
        self.knowledge_items: dict[str, list[dict[str, Any]]] = {}
        self.knowledge_pending: list[int] = []
        self.review_schedule: dict[str, dict[str, Any]] = {}
        self.review_batches: dict[str, list[str]] = {}
        if not self.examples:
            self.alerts.clear(); self.packages.clear(); self.queries.clear()
            self.simulated_date = START_DATE

    @property
    def persistent(self):
        return self._repository is not None

    def _snapshot(self):
        return serializable({**{k:getattr(self,k) for k in ('alerts','packages','queries','simulated_date',
            'event_log','memory','sandbox','follow_ups','verifications','decisions','threads','jobs',
            'agent_schema_version','environment_id','source_origin','analyses','contexts','policy_sets','knowledge_items',
            'knowledge_pending','review_schedule','review_batches')},
            'merged':sorted(self.merged)})

    def _restore(self,d):
        if app_state.is_legacy(d):
            d=app_state.to_english(d)
        for name,type in [('alerts',Alert),('packages',DecisionPackage),('queries',RecordedQuery)]:
            setattr(self,name,{k:type.model_validate(v) for k,v in d[name].items()})
        self.simulated_date=date.fromisoformat(d['simulated_date'])
        self.event_log=[LogEvent.model_validate(x) for x in d['event_log']]
        self.memory={k:[PreviousRejection.model_validate(x) for x in v] for k,v in d['memory'].items()}
        self.follow_ups={k:[FollowUp.model_validate(x) for x in v] for k,v in d.get('follow_ups',{}).items()}
        self.verifications={k:[ResultVerification.model_validate(x) for x in v] for k,v in d.get('verifications',{}).items()}
        self.merged={(AlertType(t),c) for t,c in d.get('merged',[])}
        for k,default in [('sandbox',{}),('decisions',[]),('threads',{}),('jobs',{})]: setattr(self,k,d.get(k,default))
        for k, default in [('agent_schema_version', 3), ('environment_id', 'legacy'),
                           ('source_origin', 'synthetic_kit'), ('analyses', {}), ('contexts', {}), ('policy_sets', {}),
                           ('knowledge_items', {}), ('knowledge_pending', []), ('review_schedule', {}), ('review_batches', {})]:
            setattr(self, k, d.get(k, default))
        if d.get('agent_schema_version', 0) < 3:
            if any(j['status'] == 'executing' for j in self.jobs.values()) or any(a.status == 'approved' for a in self.alerts.values()):
                raise RuntimeError('Termine las ejecuciones y trabajos v2 antes de migrar a agentes v3')
            self.agent_schema_version = 3
            self.threads.clear()
            for job in self.jobs.values():
                if job['type'] != 'inform' and job['status'] == 'pending':
                    job['status'] = 'cancelled'
            for ident, package in self.packages.items():
                if self.alerts[ident].status in ('proposal', 'in_analysis'):
                    package.requires_reanalysis = True
                    package.package_version += 1
                    self.alerts[ident].status = AlertStatus.error
            for alert in self.alerts.values():
                if alert.status in ('proposal', 'in_analysis'):
                    alert.status = AlertStatus.error
            self.record('agent_schema_migrated', None, {'from': d.get('agent_schema_version', 2), 'to': 3})

    @contextmanager
    def transaction(self):
        with self._lock:
            if getattr(self._local,'active',False):
                yield
                return
            self._local.active=True
            previous=self._snapshot()
            try:
                if not self._repository:
                    yield
                    return
                # If memory is still the same as what was last read or written, the database only sends the state if another
                # process changed it since then.
                known=self._version if previous==self._synced else None
                with self._repository.unit(known) as (c,d,version):
                    self._local.connection=c
                    if d is not None: self._restore(d)
                    read=d if d is not None else previous if version is not None else None
                    yield
                    current=self._snapshot()
                    if current!=read:  # a read-only query does not rewrite the state
                        version=self._repository.save(c,current,self.event_log)
                self._synced,self._version=current,version
            except BaseException:
                self._restore(previous)
                raise
            finally:
                self._local.active=False
                self._local.connection=None

    def enqueue(self,type,alert_id,data=None):
        existing=next((t for t in self.jobs.values() if t['type']==type and t['alert_id']==alert_id
                        and (type != 'inform' or t['data'] == (data or {}))
                        and t['status'] in ('pending','executing')),None)
        if existing:
            return existing['id']
        key=f"{type}:{alert_id}:{uuid.uuid4().hex}"
        self.jobs.setdefault(key,{'id':key,'type':type,'alert_id':alert_id,'data':data or {},
            'status':'pending','attempts':0,'lease_until':None})
        return key

    # --- clock
    def advance(self, days: int, lookout: Callable[[date], list[Detection]] | None = None,
                monitor: Monitor | None = None) -> tuple[date, list[Alert]]:
        """Atomic: if the Lookout or the monitor fail, nothing changes. With several days it detects once, on the final day;
        result verifications are done on the exact date of each crossed horizon."""
        with self._lock:
            new = min(self.simulated_date + timedelta(days=days), END_DATE)
            moved = new != self.simulated_date
            reviews = self._review_results(new, monitor) if monitor is not None and moved else []
            detections = lookout(new) if lookout is not None and moved else []
            self.simulated_date = new
            self.record("advanced_clock", None, {"simulated_date": new.isoformat()})
            for alert_id, (follow_up, queries) in reviews:
                self._apply_follow_up(alert_id, follow_up, queries)
            created = [alert for d in detections if (alert := self._add(d)) is not None]
            if moved:  # after detection: a cause that came back today competes for today's review slots
                self.schedule_reviews(new)
        self._publish_created(created)
        return new, created

    def schedule_reviews(self, cutoff):
        if str(cutoff) in self.review_batches:
            return
        waiting = (AlertStatus.awaiting_review, AlertStatus.decision_recorded)
        pending = [(aid, review) for aid, review in self.review_schedule.items()
                   if review['status'] == 'pending' and date.fromisoformat(review['review_on']) <= cutoff
                   and self.alerts[aid].status in waiting
                   and (self.alerts[aid].status == AlertStatus.awaiting_review or review.get('reason') == 'recurrence')
                   and self.alerts[aid].episode_status in ('active', 'under_observation')]
        pending.sort(key=lambda x: (-SEVERITY.index(self.alerts[x[0]].severity), x[1]['review_on'], x[0]))
        self.review_batches[str(cutoff)] = [aid for aid,_ in pending[:3]]
        for aid, review in pending[:3]:
            review['status'] = 'queued'
            self.alerts[aid].simulated_date = cutoff
            self.change_status(aid, AlertStatus.in_analysis, 'review_scheduler')
            self.enqueue('analyze', aid, {'cutoff': str(cutoff), 'scheduled_review': True})
            self.record('scheduled_agent_review', aid, {'cutoff': str(cutoff), 'review_on': review['review_on']})

    def detect(self, lookout: Callable[[date], list[Detection]] | None) -> list[Alert]:
        """Repeats the Lookout detection on the current day without moving the date: picks up what the source added that day."""
        with self._lock:
            detections = lookout(self.simulated_date) if lookout is not None else []
            created = [alert for d in detections if (alert := self._add(d)) is not None]
        self._publish_created(created)
        return created

    def _publish_created(self, created: list[Alert]) -> None:
        for alert in created:
            self.publish("created_alert", {"alert_id": alert.alert_id, "type": alert.type,
                                            "title": alert.title, "severity": alert.severity})

    def restart(self, day: date | None) -> date:
        """With a start day, later example alerts are discarded: that day they did not exist yet."""
        with self._lock:
            if any(t['status']=='executing' for t in self.jobs.values()):
                raise InvalidTransition('Espere a que termine el trabajo en curso antes de reiniciar')
            if self.persistent and getattr(self._local,'connection',None):
                from psycopg.types.json import Jsonb
                self._local.connection.execute('INSERT INTO centinela_app.simulaciones(id,contenido) VALUES(%s,%s)',
                                            (uuid.uuid4(),Jsonb(self._snapshot())))
            audit = self.event_log if self.persistent else []
            self._load()
            self.event_log = audit
            if day:
                self.simulated_date = day
                future = [a for a in self.alerts.values() if a.simulated_date > day]
                for alert in future:
                    del self.alerts[alert.alert_id]
                    self.packages.pop(alert.alert_id, None)
            self.record("restarted_simulation", None, {"simulated_date": self.simulated_date.isoformat()})
            return self.simulated_date

    # --- result verification
    def execution_date(self, alert_id: str) -> date | None:
        return next((date.fromisoformat(r["simulated_date"]) for key, r in self.sandbox.items()
                     if key.startswith(f"{alert_id}:") and "simulated_date" in r), None)

    def _review_results(self, until: date, monitor: Monitor) -> list[tuple[str, Review]]:
        reviews = []
        for alert in list(self.alerts.values()):
            execution = self.execution_date(alert.alert_id)
            if alert.status != AlertStatus.executed or execution is None:
                continue
            facts = {s.horizon_days for s in self.verifications.get(alert.alert_id, [])}
            for horizon in HORIZONS:
                if horizon in facts or execution + timedelta(days=horizon) > until:
                    continue
                review = monitor(alert, execution, horizon)
                if review is None:
                    break
                reviews.append((alert.alert_id, review))
                if review[0].result != FollowUpResult.in_progress:
                    break
        return reviews

    def _apply_follow_up(self, alert_id: str, follow_up: ResultVerification, queries: list[RecordedQuery]) -> None:
        for query in queries:
            self.queries[query.query_id] = query
        self.verifications.setdefault(alert_id, []).append(follow_up)
        self.record("verified_result", alert_id, follow_up.model_dump(mode="json"))
        if follow_up.result != FollowUpResult.in_progress:
            self.change_status(alert_id, AlertStatus(follow_up.result.value), "monitor")
        self.publish("verified_result", {"alert_id": alert_id, "horizon_days": follow_up.horizon_days,
                                               "result": follow_up.result})

    # --- alerts
    def _open(self, type: AlertType, cause_key: str) -> Alert | None:
        return next((a for a in self.alerts.values()
                     if a.type == type and a.cause_key == cause_key and a.status not in CLOSED), None)

    def _merge(self, alert: Alert, detection: Detection) -> None:
        merge = detection.merge
        for query in detection.queries:
            self.queries[query.query_id] = query
        names = {m.name for m in merge.metrics}
        alert.metrics = [m for m in alert.metrics if m.name not in names] + merge.metrics
        alert.evidence_refs = [*alert.evidence_refs, *(c.query_id for c in detection.queries)]
        alert.policy_refs = [*alert.policy_refs, *(p for p in merge.policy_refs if p not in alert.policy_refs)]
        alert.severity = max(alert.severity, merge.severity, key=SEVERITY.index)
        alert.grouped_alerts += 1
        self.merged.add((detection.type, detection.cause_key))
        self.record("merged_alert", alert.alert_id, {"type": detection.type, "cause_key": detection.cause_key})
        self.publish("merged_alert", {"alert_id": alert.alert_id, "type": detection.type})

    def _recurrence(self, alert: Alert) -> None:
        """The detector fires again after a recorded NO_ACTION: the case is queued for a bounded reanalysis instead of
        being silently discarded as an already known cause."""
        review = self.review_schedule.get(alert.alert_id)
        if review and review.get('reason') == 'recurrence' and review['status'] == 'pending':
            return  # already waiting for a slot; a finished reanalysis left the alert recorded again
        self.review_schedule[alert.alert_id] = {'review_on': str(self.simulated_date), 'status': 'pending',
                                                'reason': 'recurrence'}
        self.record('recurrence_after_no_action', alert.alert_id, {'cutoff': str(self.simulated_date)})
        self.publish('recurrence_after_no_action', {'alert_id': alert.alert_id})

    def _add(self, detection: Detection) -> Alert | None:
        # ponytail: one alert per cause in each simulation, even if it was rejected; reopening it when the problem
        # comes back after being resolved arrives with the result verification.
        cause = (detection.type, detection.cause_key)
        existing = next((a for a in self.alerts.values() if (a.type, a.cause_key) == cause), None)
        if cause in self.merged or existing is not None:
            if existing is not None and existing.status == AlertStatus.decision_recorded:
                self._recurrence(existing)
            return None
        if detection.suppressed_by and self._open(*detection.suppressed_by):
            return None  # an open alert already covers the case (plan, section 8: Inbox if there is a trend)
        if detection.merge and (destination := self._open(detection.merge.type, detection.merge.cause_key)):
            self._merge(destination, detection)
            return None
        numbers = [int(m[1]) for a in self.alerts if (m := re.fullmatch(r"A-(\d+)", a))]
        alert = detection.assemble(f"A-{max(numbers, default=0) + 1:04d}")
        for query in detection.queries:
            self.queries[query.query_id] = query
        self.alerts[alert.alert_id] = alert
        self.record("created_alert", alert.alert_id, {
            "type": alert.type, "cause_key": alert.cause_key, "detector": alert.detector.model_dump()})
        return alert

    def change_status(self, alert_id: str, to: AlertStatus, actor: str) -> Alert:
        with self._lock:
            alert = self.alerts[alert_id]
            if not valid_transition(alert.status, to):
                raise InvalidTransition(f"No se puede pasar de {spanish(str(alert.status))} a {spanish(str(to))}")
            since = alert.status
            alert.status = to
            alert.statuses_history.append(StatusChange(status=to, actor=actor, at=_now()))
            self.record("status_change", alert_id, {"since": since, "to": to, "actor": actor})
        self.publish("status_alert", {"alert_id": alert_id, "since": since, "to": to})
        return alert

    def decide(self, alert_id: str, decision: HumanDecision) -> Alert:
        with self._lock:
            if self.alerts[alert_id].status != AlertStatus.proposal:
                raise InvalidTransition("Solo se decide sobre alertas en estado propuesta")
            package=self.packages.get(alert_id)
            if package and decision.package_version is not None and decision.package_version!=package.package_version:
                raise InvalidTransition('La versión del paquete cambió; revise la propuesta actual')
            option = next((o for o in package.options if o.option_id == (decision.option_id or decision.action_id)), None) if package else None
            if (self.alerts[alert_id].closed_by_repurchase and decision.decision=='approve'
                    and (option is None or option.decision_type=='ACT')):
                raise InvalidTransition('El cliente ya recompró; esta propuesta quedó obsoleta')
            to = AlertStatus.rejected if decision.decision == DecisionType.reject else AlertStatus.approved
            if decision.decision == DecisionType.request_more_analysis:
                to = AlertStatus.in_analysis
            elif decision.decision == DecisionType.approve and option and option.decision_type != 'ACT':
                to = (AlertStatus.awaiting_review if option.decision_type in ('WAIT', 'MONITOR') else
                      AlertStatus.decision_recorded if option.decision_type == 'NO_ACTION' else AlertStatus.awaiting_input)
                if to == AlertStatus.awaiting_review:
                    self.review_schedule[alert_id] = {'review_on': str(option.review_on), 'status': 'pending',
                                                     'package_version': package.package_version}
            alert = self.change_status(alert_id, to, actor=decision.user)
            self.record("human_decision", alert_id, {**decision.model_dump(mode="json"),
                'policy_version': package.policy_version if package else 'kit-3',
                'recommended_option_id': package.recommended_option_id if package else None})
            self.decisions.append({'decision_id':uuid.uuid4().hex,'alert_id':alert_id,
                'simulated_date':str(self.simulated_date),'package_version':package.package_version if package else None,
                'recommended_action':package.recommendation.action_strategist_id if package and package.recommendation else None,
                'environment_id': self.environment_id,
                **decision.model_dump(mode='json')})
            return alert

    # --- decision memory
    @staticmethod
    def _memory_key(alert: Alert) -> str:
        return f"{alert.type}:{alert.entity.entity_id}"

    def remember_rejection(self, alert: Alert, reason: str) -> None:
        with self._lock:
            previous = PreviousRejection(alert_id=alert.alert_id, reason=reason, decided_at=_now(),
                                         as_of=self.simulated_date, environment_id=self.environment_id)
            self.memory.setdefault(self._memory_key(alert), []).append(previous)

    def rejections(self, alert: Alert) -> list[PreviousRejection]:
        return [p for p in self.memory.get(self._memory_key(alert), [])
                if p.as_of is not None and p.as_of <= alert.simulated_date
                and p.environment_id == self.environment_id]

    # --- chained event log
    def record_ai_use(self, data: dict[str, Any]) -> None:
        """If the database is unavailable, the usage stays in the log: losing the record is better than losing the
        model's already paid answer."""
        try:
            with self.transaction():
                self.record('ai_usage', None, data)
        except psycopg.Error:
            log.warning('No se pudo registrar el consumo de IA: %s', data, exc_info=True)
            return
        self.publish('ai_usage', {'supplier': data['supplier']})

    def record(self, type: str, alert_id: str | None, data: dict[str, Any]) -> LogEvent:
        with self._lock:
            if type in ('human_decision', 'verified_result'):
                data = {**data, 'environment_id': self.environment_id, 'available_on': str(self.simulated_date)}
            previous = self.event_log[-1].fingerprint if self.event_log else INITIAL_FINGERPRINT
            body = {"sequence": len(self.event_log) + 1, "type": type, "alert_id": alert_id, "data": data, "at": _now()}
            event = LogEvent(**body, previous_fingerprint=previous, fingerprint=_fingerprint(previous, body))
            self.event_log.append(event)
            if type in ('human_decision', 'verified_result'):
                self.knowledge_pending.append(event.sequence)
            return event

    def integrates_log(self) -> bool:
        previous = INITIAL_FINGERPRINT
        for e in self.event_log:
            body = e.model_dump(exclude={"previous_fingerprint", "fingerprint", "legacy"})
            if e.previous_fingerprint != previous or (not e.legacy and e.fingerprint != _fingerprint(previous, body)):
                return False
            previous = e.fingerprint
        return True

    # --- live events
    def subscribe(self) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=100)
        self._subscribers[queue] = asyncio.get_running_loop()
        return queue

    def unsubscribe(self, queue: asyncio.Queue) -> None:
        self._subscribers.pop(queue, None)

    def publish(self, event: str, data: dict[str, Any]) -> None:
        # May be called from the graph thread: each queue is fed inside its own event loop.
        for queue, loop in list(self._subscribers.items()):
            try:
                loop.call_soon_threadsafe(self._enqueue, queue, (event, data))
            except RuntimeError:
                self.unsubscribe(queue)

    def _enqueue(self, queue: asyncio.Queue, item: tuple[str, dict[str, Any]]) -> None:
        try:
            queue.put_nowait(item)
        except asyncio.QueueFull:
            self.unsubscribe(queue)

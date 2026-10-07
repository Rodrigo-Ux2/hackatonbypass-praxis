"""Canonical decision knowledge. Repository-independent filtering and statistical evaluation."""
import math
from datetime import date, timedelta
from typing import Protocol

from contracts.agentic import KnowledgeItem, OutcomeEvent, Provenance, RetrievedKnowledge

RULES = {
    'repurchase_7d': ('churning_customer', 'recompro', 1),
    'recovery_90pct_7d': ('receivables', 'pct_recovered', 90),
}
RECEIVABLES = {'growing_arrears', 'overdue_receivables', 'over_credit_limit', 'receivables_concentration'}
RULE_VERSION = 'binary-outcomes-1'


class KnowledgeRepository(Protocol):
    def revisions(self) -> list[KnowledgeItem]: ...
    def append(self, item: KnowledgeItem) -> None: ...


class MemoryKnowledgeRepository:
    def __init__(self, records=None):
        self.records = records if records is not None else {}

    def revisions(self):
        return [KnowledgeItem.model_validate(i) for versions in self.records.values() for i in versions]

    def append(self, item):
        versions = self.records.setdefault(item.knowledge_id, [])
        if versions and item.version != versions[-1]['version'] + 1:
            raise ValueError('Versión de conocimiento obsoleta')
        if not versions and item.version != 1:
            raise ValueError('La primera versión debe ser uno')
        versions.append(item.model_dump(mode='json'))


class PostgresKnowledgeRepository(MemoryKnowledgeRepository):
    """Canonical records participate in Store's serializable PostgreSQL unit of work.

    Using the existing JSONB aggregate avoids a second, non-atomic copy of knowledge.
    Only repository storage differs; retrieval and evaluation below are shared.
    """
    def __init__(self, store):
        if not store.persistent:
            raise ValueError('Se requiere Store persistente')
        super().__init__(store.knowledge_items)


def repository(store):
    return PostgresKnowledgeRepository(store) if store.persistent else MemoryKnowledgeRepository(store.knowledge_items)


def latest(repo, cutoff, environment_id):
    found = {}
    for i in repo.revisions():
        if i.provenance.environment_id != environment_id or i.available_on > cutoff:
            continue
        old = found.get(i.knowledge_id)
        if old is None or old.version < i.version:
            found[i.knowledge_id] = i
    return found


def retrieve(repo, *, scenario, entity_id, case_id, as_of, environment_id, policy_version='kit-3',
             max_tokens=12000, similarities=None, precedent_limit=5):
    candidates = [i for i in latest(repo, as_of, environment_id).values()
                  if i.scenario == scenario and i.valid_from <= as_of
                  and (i.expires_on is None or as_of < i.expires_on)
                  and i.status in ('observed', 'provisional', 'validated')
                  and (i.authority != 'validated' or i.status == 'validated')]
    similarities = similarities or {}
    candidates.sort(key=lambda i: (i.case_id != case_id, i.entity_id != entity_id,
        i.policy_version != policy_version, not bool(i.payload.get('outcome_refs') or i.kind == 'outcome'),
        -i.available_on.toordinal(), -similarities.get(i.knowledge_id, 0), i.knowledge_id))
    limits = {'precedent': precedent_limit, 'validated': 5, 'provisional': 3}
    selected = []; consumed = 0
    # Explicit contradiction links reserve evidence without a second search system.
    linked = {ref for i in candidates for ref in i.contradicts}
    candidates.sort(key=lambda i: not (i.contradicts or i.knowledge_id in linked))
    for item in candidates:
        if item.kind == 'outcome':
            continue  # Outcomes are attached to precedents; raw metrics are not prose evidence.
        group = 'precedent' if item.kind == 'precedent' else 'validated' if item.status == 'validated' else 'provisional'
        # UTF-8 bytes upper-bound the token count without depending on a provider tokenizer.
        size = len(item.model_dump_json().encode('utf-8'))
        if limits[group] <= 0 or consumed + size > max_tokens:
            continue
        selected.append(RetrievedKnowledge(item=item, rank=len(selected) + 1,
            similarity=similarities.get(item.knowledge_id)))
        limits[group] -= 1
        consumed += size
    return selected


def wilson_lower(positive, total):
    if not total:
        return 0.0
    z = 1.959963984540054  # lower end of the two-sided 95% Wilson interval
    p = positive / total
    return (p + z*z/(2*total) - z*math.sqrt(p*(1-p)/total + z*z/(4*total*total))) / (1 + z*z/total)


def evaluate(item, outcomes, as_of):
    """An operational gate for absolute rates, never a causal or comparative test."""
    rule = RULES.get(item.rule_id)
    if (not rule or set(item.population) != {'scenario', 'action_id', 'policy_version'}
            or not all(item.population.values())):
        return item.model_copy(update={'status': 'suspended', 'authority': 'hypothesis',
            'evaluation': {'reason': 'unregistered_rule_or_population'}})
    if item.evaluation.get('rule_version') not in (None, RULE_VERSION):
        return item.model_copy(update={'status':'suspended','authority':'hypothesis',
            'evaluation':{'reason':'incompatible_rule_version'}})
    compatible = (item.scenario == rule[0] or rule[0] == 'receivables' and item.scenario in RECEIVABLES)
    if not compatible:
        return item.model_copy(update={'status': 'suspended', 'authority': 'hypothesis',
                                      'evaluation': {'reason': 'incompatible_rule'}})
    eligible = []; seen = set(); entity_windows = {}
    for o in sorted(outcomes, key=lambda o: (o.execution_date, o.case_id, o.event_id)):
        if (o.provenance.environment_id != item.provenance.environment_id or o.observed_on > as_of
                or o.execution_date <= item.valid_from or o.horizon_days != 7
                or o.observed_on != o.execution_date + timedelta(days=7)
                or any(getattr(o, k) != v for k, v in item.population.items())
                or o.provenance.origin != item.provenance.origin
                or o.case_id in seen or rule[1] not in o.metrics):
            continue
        value = o.metrics[rule[1]]
        if not math.isfinite(value) or value < 0 or (rule[1] == 'recompro' and value not in (0, 1)):
            return item.model_copy(update={'status': 'suspended', 'authority': 'hypothesis',
                                          'evaluation': {'reason': 'invalid_observation'}})
        if o.execution_date <= entity_windows.get(o.entity_id, date.min):
            continue
        seen.add(o.case_id); entity_windows[o.entity_id] = o.observed_on
        eligible.append(o)
    total = len(eligible); positive = sum(o.metrics[rule[1]] >= rule[2] for o in eligible)
    entities = len({o.entity_id for o in eligible})
    lower = wilson_lower(positive, total)
    enough = total >= 30 and entities >= 10
    promote = enough and lower >= .70
    operational = item.provenance.origin == 'operational'
    status = item.status
    if not enough:
        status = 'provisional'
    elif promote:
        status = 'validated' if operational else 'provisional'
    elif lower < .65:
        status = 'provisional'
    else:
        status = 'review_pending'
    result = item.model_copy(deep=True, update={'status': status,
        'authority': 'validated' if status == 'validated' else 'hypothesis',
        'evaluation': {'rule_version': RULE_VERSION, 'cases': total, 'entities': entities,
            'positive': positive, 'lower_bound': lower, 'would_promote': promote and not operational,
            'evaluated_on': str(as_of), 'outcome_refs': [o.event_id for o in eligible]}})
    if status == 'validated':
        result.expires_on = as_of + timedelta(days=90)
    return result


def action_key(alternative):
    """Stable identity of an intervention across cases. Plan ids are positional (plan_1 differs from case to case)
    and composite ids depend on the composition order, so populations use the sorted set of catalog actions."""
    return '+'.join(sorted(alternative.components)) if alternative.components else alternative.action_id


def seed_candidates(store, alert, package):
    rule = 'repurchase_7d' if str(alert.type) == 'churning_customer' else (
        'recovery_90pct_7d' if str(alert.type) in RECEIVABLES else None)
    if rule is None:
        return
    from agents.context import digest
    repo = repository(store)
    for option in package.options:
        alternative = next((a for a in package.alternatives if a.action_id == option.action_id), None)
        if option.decision_type != 'ACT' or alternative is None:
            continue
        key = action_key(alternative)
        population = {'scenario': str(alert.type), 'action_id': key, 'policy_version': package.policy_version}
        ident = 'hypothesis-' + digest([store.environment_id, rule, population])[:24]
        if ident in store.knowledge_items:
            continue
        repo.append(KnowledgeItem(knowledge_id=ident, kind='inference', status='provisional', authority='hypothesis',
            claim=f'Hipótesis de tasa absoluta de al menos 70% para {rule}; no estima efecto de la acción.',
            scenario=str(alert.type), action_id=key, valid_from=store.simulated_date,
            available_on=store.simulated_date, policy_version=package.policy_version, rule_id=rule, population=population,
            provenance=Provenance(origin=store.source_origin, environment_id=store.environment_id,
                                  source_refs=[package.analysis_id or alert.alert_id])))


def process_pending(store):
    """Idempotent event ingestion in the same transaction as canonical knowledge."""
    repo = repository(store)
    for sequence in list(store.knowledge_pending):
        event = next((e for e in store.event_log if e.sequence == sequence), None)
        if event is None or event.data.get('environment_id') != store.environment_id:
            store.knowledge_pending.remove(sequence)
            continue
        a = store.alerts.get(event.alert_id)
        if a is None:
            store.knowledge_pending.remove(sequence)
            continue
        d = event.data; day = date.fromisoformat(d['available_on'])
        ident = f'{store.environment_id}:event:{sequence}'
        if ident in store.knowledge_items:
            store.knowledge_pending.remove(sequence)
            continue
        provenance = Provenance(origin=store.source_origin, environment_id=store.environment_id,
                                source_refs=[f'event:{sequence}'])
        if event.type == 'human_decision':
            repo.append(KnowledgeItem(knowledge_id=ident, kind='precedent', status='observed', authority='observed',
                claim=d.get('reason') or f"Decisión humana registrada: {d['decision']}", scenario=str(a.type),
                entity_id=a.entity.entity_id, case_id=a.alert_id, action_id=d.get('action_id'),
                policy_version=d.get('policy_version', 'kit-3'), valid_from=day, available_on=day,
                provenance=provenance, payload=d))
        elif event.type == 'verified_result':
            execution = next((x for x in store.sandbox.values() if x.get('alert_id') == a.alert_id
                              and x.get('simulated_date') == d['execution_date']), None)
            if execution:
                outcome = OutcomeEvent(event_id=ident, case_id=a.alert_id, entity_id=a.entity.entity_id,
                    scenario=str(a.type), action_id=execution.get('action_key', execution['action_id']),
                    policy_version=execution.get('policy_version', 'kit-3'),
                    execution_date=date.fromisoformat(d['execution_date']), observed_on=date.fromisoformat(d['review_date']),
                    horizon_days=d['horizon_days'], metrics={m['name']: m['value'] for m in d['metrics']}, provenance=provenance)
                repo.append(KnowledgeItem(knowledge_id=ident, kind='outcome', status='observed', authority='observed',
                    claim=d['summary'], scenario=str(a.type), case_id=a.alert_id, entity_id=a.entity.entity_id,
                    valid_from=outcome.observed_on, available_on=day, provenance=provenance,
                    action_id=outcome.action_id, payload=outcome.model_dump(mode='json')))
                for p in latest(repo, day, store.environment_id).values():
                    if p.kind == 'precedent' and p.case_id == a.alert_id:
                        updated = p.model_copy(deep=True)
                        updated.version += 1; updated.available_on = day
                        updated.payload.setdefault('outcome_refs', []).append(ident)
                        repo.append(updated)
        store.knowledge_pending.remove(sequence)
    current = latest(repo, store.simulated_date, store.environment_id)
    outcomes = [OutcomeEvent.model_validate(i.payload) for i in current.values() if i.kind == 'outcome']
    for item in current.values():
        if item.kind != 'inference' or not item.rule_id or item.status in ('suspended', 'deprecated'):
            continue
        if item.evaluation.get('human_review'):
            continue
        updated = evaluate(item, outcomes, store.simulated_date)
        if ({k:v for k,v in updated.evaluation.items() if k != 'evaluated_on'} ==
                {k:v for k,v in item.evaluation.items() if k != 'evaluated_on'}):
            if item.expires_on and store.simulated_date >= item.expires_on and item.status == 'validated':
                updated = item.model_copy(update={'status': 'review_pending', 'authority': 'hypothesis'}, deep=True)
            else:
                continue
        if updated.model_dump() != item.model_dump():
            updated.version += 1; updated.available_on = store.simulated_date
            repo.append(updated)
            store.record('knowledge_evaluated', item.case_id, {'knowledge_id': item.knowledge_id,
                'version': updated.version, 'status': updated.status, **updated.evaluation})

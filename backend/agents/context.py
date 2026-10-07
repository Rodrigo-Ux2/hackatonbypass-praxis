"""Canonical, scoped fingerprints and context revisions."""
import hashlib
import json
from dataclasses import asdict
from datetime import date, datetime
from decimal import Decimal

from contracts.agentic import AnalyticalSignal, ApprovalDependency, DecisionContext


def canonical(value):
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, (int, float, Decimal)):
        number = Decimal(str(value))
        if not number.is_finite():
            raise ValueError('Evidencia numérica no finita')
        return format(number.normalize(), 'f')
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): canonical(v) for k, v in sorted(value.items())}
    if isinstance(value, (list, tuple)):
        return [canonical(v) for v in value]
    return value


def digest(value):
    return hashlib.sha256(json.dumps(canonical(value), sort_keys=True, ensure_ascii=False,
                                    separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def query_fingerprint(q):
    records = [canonical(dict(zip(q.columns, row))) for row in q.rows]
    records.sort(key=lambda r: json.dumps(r, sort_keys=True))
    return digest({'name': q.name, 'parameters': q.parameters, 'cutoff': q.cutoff_date,
                   'definition': q.sql_hash, 'columns': sorted(q.columns), 'rows': records, 'trimmed': q.trimmed})


def policy_fingerprint(policies):
    return digest(sorted((p.chunk_id, p.version, p.fingerprint) for p in policies))


def seal(option, queries, policies, cutoff):
    deps = [ApprovalDependency(name=queries[i].name, parameters=queries[i].parameters,
                fingerprint=query_fingerprint(queries[i])) for i in dict.fromkeys(option.evidence_refs)]
    data = {'decision_rules': 'option-matrix-1', 'dependencies': sorted((d.name, digest(d.parameters), d.fingerprint) for d in deps),
            'policies': policy_fingerprint(policies), 'cutoff': cutoff,
            'option': option.model_dump(exclude={'dependencies', 'approval_fingerprint', 'evidence_refs'})}
    return option.model_copy(update={'dependencies': deps, 'approval_fingerprint': digest(data)}, deep=True)


def signals(queries, cutoff):
    output = []
    for q in queries.values():
        if not q.name.startswith('ml_') and q.name != 'pricing_simulation':
            continue
        records = [dict(zip(q.columns, row)) for row in q.rows]
        absent = not records or any(r.get('status') in ('without_model', 'NO_DISPONIBLE', 'unavailable') for r in records)
        output.append(AnalyticalSignal(signal_id=q.query_id, kind='prediction',
            status='stale' if q.cutoff_date > cutoff else 'unavailable' if absent else 'experimental',
            as_of=cutoff, data_cutoff=q.cutoff_date, method=q.name, source_refs=[q.query_id],
            value=records, limitations=['Metadatos de entrenamiento y calibración no declarados por este proveedor.']))
    return output


def revise(context: DecisionContext, queries, *, used_tools=None, questions=None, contradictions=None, results=None, budget=None):
    return context.model_copy(deep=True, update={
        'context_version': context.context_version + 1,
        'observations': [q.model_dump(mode='json') for q in queries.values()],
        'analytical_signals': [*signals(queries, context.as_of),
                              *(s for s in context.analytical_signals if s.signal_id not in {q.query_id for q in queries.values()}
                                and s.method not in {q.name for q in queries.values() if q.name.startswith('ml_')})],
        'used_tools': context.used_tools if used_tools is None else used_tools,
        'unresolved_questions': context.unresolved_questions if questions is None else questions,
        'contradictions': context.contradictions if contradictions is None else contradictions,
        'scenario_results': context.scenario_results if results is None else results,
        'budgets': budget or context.budgets})


def policy_data(policies):
    return [{**asdict(p), 'valid_from': p.valid_from.isoformat()} for p in policies]


class ContextConflict(ValueError):
    pass


def persist_context(store, analysis_id, raw):
    """Stores an immutable revision inside a Store transaction. Observations already live in `store.queries` and the
    policies are fixed for the whole analysis, so a revision keeps references instead of a second copy."""
    record = store.analyses[analysis_id]
    key = digest(raw['policies'])  # many analyses share the same policy set: it is stored once
    if record.setdefault('policies_ref', key) != key:
        raise ContextConflict('Las políticas no cambian dentro de un análisis')
    store.policy_sets.setdefault(key, raw['policies'])
    missing = [q['query_id'] for q in raw['observations'] if q['query_id'] not in store.queries]
    if missing:
        raise ContextConflict(f'Observaciones sin registrar: {", ".join(missing)}')
    unknown = [m['item']['knowledge_id'] for m in raw['memory']
               if not any(v['version'] == m['item']['version'] for v in store.knowledge_items.get(m['item']['knowledge_id'], []))]
    if unknown:
        raise ContextConflict(f'Conocimiento sin versión registrada: {", ".join(unknown)}')
    entry = {**{k: v for k, v in raw.items() if k != 'policies'},
             'observations': [q['query_id'] for q in raw['observations']],
             # Knowledge items are versioned and append-only in the store: the revision keeps the exact version seen.
             'memory': [{**{k: v for k, v in m.items() if k != 'item'}, 'knowledge_id': m['item']['knowledge_id'],
                         'version': m['item']['version']} for m in raw['memory']]}
    versions = store.contexts.setdefault(analysis_id, [])
    existing = next((v for v in versions if v['context_version'] == entry['context_version']), None)
    if existing is None:
        versions.append(entry)
    elif existing != entry:
        raise ContextConflict('No se puede sobrescribir una revisión de contexto')


def stored_context(store, analysis_id, version) -> DecisionContext:
    entry = next(v for v in store.contexts[analysis_id] if v['context_version'] == version)
    observations = [o if isinstance(o, dict) else store.queries[o].model_dump(mode='json')
                    for o in entry['observations']]
    record = store.analyses[analysis_id]
    policies = entry.get('policies') or record.get('policies') or store.policy_sets[record['policies_ref']]
    memory = [m if 'item' in m else {**{k: v for k, v in m.items() if k not in ('knowledge_id', 'version')},
              'item': next(v for v in store.knowledge_items[m['knowledge_id']] if v['version'] == m['version'])}
              for m in entry.get('memory', [])]
    return DecisionContext.model_validate({**entry, 'observations': observations, 'policies': policies, 'memory': memory})

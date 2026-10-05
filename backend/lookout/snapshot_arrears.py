"""FIN-POL-004 detector over the kit snapshot (CSV), for the offline evaluation (tools/evaluate_kit.py).

The API uses the SQL Lookout of lookout/arrears.py; this one does not run in the live sweep so as not to duplicate arrears alerts.
"""
from datetime import datetime, timezone
from types import SimpleNamespace

from adapters.ids import key_hash
from contracts.alert import Alert, StatusChange, Confidence, Detector, Entity, Impact, Metric
from data.arrears import queries, metrics


def detect(s):
    for cid in sorted(s.customers):
        m = metrics(s, cid)
        if not any(m[k] for k in ('due_date_alert', 'credit_limit_alert', 'deterioration_alert')):
            continue
        qs = queries(s, SimpleNamespace(entity=SimpleNamespace(entity_id=cid)))
        q = qs[-1]; now = datetime.now(timezone.utc)
        episode = f'arrears:{cid}:{s.cutoff}'
        yield Alert(alert_id='M-'+key_hash(episode),
            type='growing_arrears', entity=Entity(entity_type='customer', entity_id=cid, label=f'Cliente {cid}'),
            cause_key=episode, episode=episode, title=f'{cid}: revisar vencimientos, cupo o deterioro del pago',
            severity='high' if m['max_overdue_days'] > 60 else 'medium', inbox='inbox',
            impact=Impact(amount_cop=round(m['open_balance_cop']), impact_type='at_risk',
                formula_id='open_balance', query_ids=[qs[2].query_id], exposure_id=f'receivables:{cid}',
                assumptions=['Saldo expuesto; no es pérdida ni recuperación atribuible.']),
            confidence=Confidence(level='high', nature='official_rule', reason='Incumplimiento observable, no probabilidad de impago.'),
            metrics=[Metric(name=k, value=float(m[k]), unit=u, query_id=q.query_id) for k,u in
                [('max_overdue_days','días'),('open_balance_cop','COP'),('credit_limit_cop','COP')]] +
                ([Metric(name='increase_pct',value=m['increase_pct'],unit='%',query_id=q.query_id)] if m['increase_pct'] is not None else []),
            evidence_refs=[x.query_id for x in qs], detector=Detector(detector_id='customer_arrears',detector_version='1.0'),
            simulated_date=s.cutoff, data_version=s.version, status='new', created_at=now,
            statuses_history=[StatusChange(status='new',actor='lookout',at=now)])


def sweep(store, snapshot):
    new = []; detected = list(detect(snapshot)); affected = {a.entity.entity_id for a in detected}
    for previous in store.alerts.values():
        if previous.type=='growing_arrears' and previous.episode_status=='active' and previous.entity.entity_id not in affected:
            previous.episode_status='under_observation'
    for a in detected:
        # A reviewed closure does not reopen the same episode at the same cutoff.
        if a.alert_id in store.alerts and store.alerts[a.alert_id].episode_status == 'closed':
            continue
        previous = next((p for p in store.alerts.values() if p.type==a.type and p.entity==a.entity
                       and p.episode_status in ('active','under_observation')),None)
        if previous:
            a.alert_id=previous.alert_id; a.episode=previous.episode; a.cause_key=previous.cause_key
            previous.episode_status='active'
        for q in queries(snapshot,a): store.queries[q.query_id]=q
        if not previous:
            store.alerts[a.alert_id]=a; new.append(a.alert_id)
            store.record('detected_alert',a.alert_id,{'type':str(a.type),'episode':a.episode})
        elif previous.status=='new':
            a.statuses_history=previous.statuses_history; a.created_at=previous.created_at
            store.alerts[a.alert_id]=a
    return new

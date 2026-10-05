"""Independent commercial detector. Correlating does not merge cases or risks."""
from datetime import datetime, timezone

from adapters.ids import key_hash
from contracts.alert import Alert, StatusChange, Confidence, Detector, Entity, Impact, Metric
from data.churn import LABELS, signals

CHURN_QUERIES=('customer_activity','commercial_exposure','churn_windows','churn_signals','churn_cohorts')


def _deterioration(snapshot,cid,now):
    s=signals(snapshot,cid)
    if not s['num_signals']:
        return None
    q=snapshot.query('churn_signals',cid); exposure=snapshot.query('commercial_exposure',cid)
    e=snapshot.exposure(cid); episode=f'deterioration_customer:{cid}:{snapshot.cutoff}'
    ident=key_hash(episode)
    description=', '.join(LABELS[code] for code in s['signals'].split(', '))
    return Alert(alert_id=f'F-{ident}',type='churning_customer',entity=Entity(
        entity_type='customer',entity_id=cid,label=f'Cliente {cid}'),cause_key=episode,episode=episode,
        title=f"{cid}: revisar {description}",
        severity='low',inbox='digest',
        impact=Impact(amount_cop=e['exposure_30d_cop'],impact_type='at_risk',
            formula_id='sales_90d_active_per_30_over_90',query_ids=[exposure.query_id],horizon_days=30,
            assumptions=[e['assumption'],'Es volumen de referencia, no monto perdido por la caída parcial.'],
            exposure_id=f'sales:{cid}:30d'),
        confidence=Confidence(level='low',nature='exploratory_rule',
            reason='Deterioro observable con causa desconocida; umbrales pendientes de calibración.'),
        metrics=[Metric(name='num_signals',value=s['num_signals'],unit='señales',query_id=q.query_id)],
        evidence_refs=[snapshot.query(n,cid).query_id for n in CHURN_QUERIES],
        detector=Detector(detector_id='customer_deterioration',detector_version='2.0'),
        simulated_date=snapshot.cutoff,status='new',statuses_history=[StatusChange(status='new',actor='lookout',at=now)],
        created_at=now,data_version=snapshot.version)


def detect(snapshot):
    now=datetime.now(timezone.utc)
    for cid in sorted(snapshot.customers):
        a=snapshot.activity(cid)
        if not a['violates_cadence_rule']:
            if partial:=_deterioration(snapshot,cid,now):
                yield partial
            continue
        regular=a['cv'] is not None and a['cv']<.5
        q=snapshot.query('customer_activity',cid); impact=snapshot.query('commercial_exposure',cid)
        e=snapshot.exposure(cid); episode=f"churning_customer:{cid}:{a['last_purchase']}"
        ident=key_hash(episode)
        yield Alert(alert_id=f'F-{ident}',type='churning_customer',entity=Entity(
            entity_type='customer',entity_id=cid,label=f'Cliente {cid}'),cause_key=episode,episode=episode,
            title=f"{cid} lleva {a['days_without_purchase']} días sin comprar; revisar su actividad comercial",
            severity=('high' if a['interval_times']>6 else 'medium') if regular else 'low',
            inbox='inbox' if regular else 'digest',
            impact=Impact(amount_cop=e['exposure_30d_cop'],impact_type='at_risk',
                formula_id='sales_90d_active_per_30_over_90',query_ids=[impact.query_id],horizon_days=30,
                assumptions=[e['assumption']],exposure_id=f'sales:{cid}:30d'),
            confidence=Confidence(level='high' if regular else 'low',nature='statistical_regularity',
                reason='Ruptura de un patrón regular; no es probabilidad de abandono.' if regular else
                       'Compras irregulares: señal para revisión, no abandono confirmado.'),
            metrics=[Metric(name=k,value=a[k],unit=u,threshold=t,query_id=q.query_id)
                      for k,u,t in [('days_without_purchase','días',None),('avg_interval_days','días',None),
                                    ('cv','coefficient','< 0,5 para bandeja'),('interval_times','times','> 3')] if a[k] is not None],
            evidence_refs=[snapshot.query(n,cid).query_id for n in CHURN_QUERIES],
            detector=Detector(detector_id='customer_cadence',detector_version='2.0'),
            simulated_date=snapshot.cutoff,status='new',statuses_history=[StatusChange(status='new',actor='lookout',at=now)],
            created_at=now,data_version=snapshot.version)


def relate(alert,other,snapshot):
    """Links by entity and period. Never evidence of cause nor a dependency for detecting."""
    cid=alert.entity.entity_id; customer=snapshot.customers[cid]
    skus={r['sku'] for r in snapshot.customer_lines[cid]}
    lines={r['line'] for r in snapshot.customer_lines[cid]}
    return sorted(a.alert_id for a in other if a.alert_id!=alert.alert_id
        and a.type!=alert.type and a.simulated_date<=snapshot.cutoff
        and (snapshot.cutoff-a.simulated_date).days<=90
        and ((a.entity.entity_type=='customer' and a.entity.entity_id==cid)
             or (a.entity.entity_type=='sku' and a.entity.entity_id in skus)
             or (a.entity.entity_type=='warehouse_sku' and a.entity.entity_id.split(':')[0] in skus)
             or (a.entity.entity_type=='line' and a.entity.entity_id in lines)
             or (a.entity.entity_type=='salesperson' and a.entity.entity_id==customer['salesperson_id'])))


def sweep(store,snapshot):
    new=[]
    # A repurchase closes the commercial episode without changing the receivables case.
    for a in list(store.alerts.values()):
        if a.type!='churning_customer' or not a.episode or a.episode_status not in ('active','under_observation'): continue
        if a.episode.startswith('deterioration_customer:'): continue
        if a.entity.entity_id not in snapshot.customers: continue
        last=snapshot.activity(a.entity.entity_id)['last_purchase']
        if last and str(last)>a.episode.rsplit(':',1)[-1]:
            a.closed_by_repurchase=True
            a.episode_status='recovered'
            a.date_closure=snapshot.cutoff
            a.reason_closure='Recompra observada; no demuestra recuperación sostenida ni efecto causal.'
            q=snapshot.query('customer_activity',a.entity.entity_id)
            store.queries[q.query_id]=q; a.closure_query_ids=[q.query_id]
            store.record('observed_repurchase',a.alert_id,{'date':str(last),'attributable_to_action':False})
    for a in store.alerts.values():
        if a.type=='churning_customer' and a.episode and a.episode.startswith('deterioration_customer:') and a.episode_status in ('active','under_observation'):
            s=signals(snapshot,a.entity.entity_id)
            status='under_observation' if not s['num_signals'] else 'active'
            if status != a.episode_status:
                a.episode_status=status
                store.record('observed_episode',a.alert_id,{'status':status,'cutoff':str(snapshot.cutoff)})
    for a in detect(snapshot):
        # Deterioration with continuous purchases keeps a case during its review.
        active=next((prev for prev in store.alerts.values()
            if prev.type==a.type and prev.entity.entity_id==a.entity.entity_id
            and prev.episode and prev.episode.startswith('deterioration_customer:')
            and a.episode.startswith('deterioration_customer:')
            and prev.episode_status in ('active','under_observation')),None)
        if active:
            a.alert_id=active.alert_id; a.episode=active.episode; a.cause_key=active.cause_key
        for q in (snapshot.query(n,a.entity.entity_id) for n in CHURN_QUERIES):
            store.queries[q.query_id]=q
        a.related=relate(a,store.alerts.values(),snapshot)
        previous=store.alerts.get(a.alert_id)
        if previous:
            # Keep the approvable cutoff/evidence immutable throughout its workflow.
            previous.related=a.related
            if previous.status=='new':
                a.statuses_history=previous.statuses_history; a.created_at=previous.created_at
                a.episode_status=previous.episode_status
                store.alerts[a.alert_id]=a
        else:
            store.alerts[a.alert_id]=a; new.append(a.alert_id)
            store.record('detected_alert',a.alert_id,{'type':str(a.type),'episode':a.episode})
    return new

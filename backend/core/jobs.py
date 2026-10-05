"""Durable queue for the demo; lease and idempotent execution survive a restart."""
import logging
from datetime import datetime, timedelta, timezone

from contracts.package import HumanDecision

log=logging.getLogger(__name__)


def process_one(store,orchestrator):
    now=datetime.now(timezone.utc)
    with store.transaction():
        job=next((t for t in store.jobs.values() if (orchestrator is not None or t['type']=='inform')
                     and (t['status']=='pending' or
                     (t['status']=='executing' and datetime.fromisoformat(t['lease_until'])<now))),None)
        if job is None: return False
        if job['attempts']>=3:
            job['status']='error'; store.record('exhausted_job',job['alert_id'],{'id':job['id']})
            return True
        job['status']='executing'; job['attempts']+=1
        job['lease_until']=(now+timedelta(minutes=15)).isoformat()
        ident=job['id']; aid=job['alert_id']; type=job['type']; data=job['data']
    try:
        if type=='inform':
            from agents.report import inform
            inform(store, aid)
        elif type=='analyze':
            if store.alerts[aid].status in ('in_analysis','error'):
                orchestrator.analyze(aid)
        else:
            if store.alerts[aid].status in ('approved','rejected'):
                orchestrator.resume(aid,HumanDecision.model_validate(data))
        with store.transaction():
            store.jobs[ident]['status']='error' if store.alerts[aid].status=='error' else 'completed'
    except Exception:
        log.exception('Trabajo fallido: %s',ident)
        with store.transaction():
            store.jobs[ident]['status']='pending'
    return True

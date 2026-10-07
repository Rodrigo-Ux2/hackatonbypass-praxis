"""API integration for v3 decisions; remote evidence reads happen outside Store transactions."""
from datetime import date, timedelta

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from agents.context import digest, seal, stored_context
from agents.decision_catalog import ROLES
from agents.environment import _policies, _queries
from agents.executor import ActionNotAllowed, validate
from contracts.agentic import KnowledgeReview
from contracts.alert import AlertStatus
from contracts.package import HumanDecision
from knowledge.decision_memory import latest, process_pending, repository


def decide(store, orchestrator, alert_id, decision, tasks, schedule):
    with store.transaction():
        alert = store.alerts.get(alert_id)
        if alert is None:
            raise HTTPException(404, ('alert_not_found', 'No existe la alerta'))
        package = store.packages.get(alert_id)
        if alert.status != AlertStatus.proposal or package is None:
            raise HTTPException(409, ('invalid_transition', 'Solo se decide una propuesta disponible'))
        if decision.role not in ROLES.get(str(alert.type), []):
            raise HTTPException(403, ('role_not_allowed', 'El rol no corresponde al escenario'))
        if decision.package_version != package.package_version:
            raise HTTPException(409, ('obsolete_version', 'Revise la versión vigente'))
        if alert.episode_status not in ('active', 'under_observation'):
            raise HTTPException(409, ('closed_episode', 'El episodio está cerrado'))
        option = next((o for o in package.options if o.option_id == decision.option_id), None)
        if decision.decision in ('approve', 'edit') and option is None:
            raise HTTPException(409, ('option_not_allowed', 'La opción no pertenece al paquete'))
        captured = digest(package.model_dump(mode='json'))
        version = package.package_version
        thread = store.threads.get(alert_id)
    if decision.decision in ('approve', 'edit'):
        if orchestrator is None or not orchestrator.paused(alert_id):
            raise HTTPException(409, ('without_pause', 'Se requiere un análisis vigente esperando aprobación'))
        try:
            orchestrator.validate_decision(alert_id, decision)
        except ActionNotAllowed as error:
            raise HTTPException(409, ('action_not_allowed', str(error))) from error
    if decision.decision == 'request_more_analysis' and orchestrator is None:
        raise HTTPException(503, ('without_agents', 'No hay proveedor de análisis disponible'))
    with store.transaction():
        package = store.packages[alert_id]; alert = store.alerts[alert_id]
        if (package.package_version != version or captured != digest(package.model_dump(mode='json'))
                or store.threads.get(alert_id) != thread or alert.status != AlertStatus.proposal):
            raise HTTPException(409, ('obsolete_version', 'La propuesta cambió durante la validación'))
        option = next((o for o in package.options if o.option_id == decision.option_id), None)
        if decision.decision == 'edit':
            old = option.model_dump(mode='json')
            if option.decision_type == 'ACT':
                alternative = next(a for a in package.alternatives if a.action_id == option.action_id)
                try:
                    validate(alternative, decision.parameters)
                except ActionNotAllowed as error:
                    raise HTTPException(422, ('invalid_parameters', str(error))) from error
                alternative.parameters = decision.parameters
                option.parameters = decision.parameters
            elif option.decision_type in ('WAIT', 'MONITOR'):
                if set(decision.parameters) != {'review_on'}:
                    raise HTTPException(422, ('invalid_parameters', 'Solo se puede editar review_on'))
                try:
                    review_on = date.fromisoformat(decision.parameters['review_on'])
                except (ValueError, TypeError):
                    raise HTTPException(422, ('invalid_date', 'review_on debe ser una fecha ISO'))
                if review_on <= store.simulated_date:
                    raise HTTPException(422, ('invalid_date', 'La revisión debe ser posterior al corte'))
                option.review_on = review_on
            else:
                raise HTTPException(422, ('invalid_parameters', 'Esta opción requiere reanálisis para cambiarla'))
            context = stored_context(store, package.analysis_id, package.context_version)
            sealed = seal(option, _queries(context), _policies(context), context.as_of)
            package.options = [sealed if o.option_id == option.option_id else o for o in package.options]
            package.package_version += 1
            store.record('edited_proposal', alert_id, {'package_version': package.package_version,
                'option_id': option.option_id, 'previous': old, 'current': sealed.model_dump(mode='json'), 'user': decision.user})
            store.decisions.append({'alert_id': alert_id, 'simulated_date': str(store.simulated_date),
                'environment_id': store.environment_id, 'previous_params': old['parameters'], **decision.model_dump(mode='json')})
            return alert
        resolved = HumanDecision.model_validate({**decision.model_dump(mode='json'),
                                                'action_id': option.action_id if option else None})
        alert = store.decide(alert_id, resolved)
        if decision.decision == 'request_more_analysis':
            store.review_schedule[alert_id] = {'status': 'requested', 'questions': [decision.reason]}
            schedule('analyze', alert_id, tasks)
        elif orchestrator is not None and orchestrator.paused(alert_id):
            schedule('resume', alert_id, tasks, resolved)
        process_pending(store)
        return alert


def knowledge_router(get_store):
    router = APIRouter(prefix='/knowledge', tags=['knowledge'])

    @router.get('')
    def list_knowledge():
        store = get_store()
        with store.transaction():
            process_pending(store)
            return list(latest(repository(store), store.simulated_date, store.environment_id).values())

    @router.get('/{knowledge_id}')
    def get_knowledge(knowledge_id: str):
        store = get_store()
        with store.transaction():
            process_pending(store)
            item = latest(repository(store), store.simulated_date, store.environment_id).get(knowledge_id)
            if item is None:
                raise HTTPException(404, ('knowledge_not_found', 'No existe conocimiento visible al corte'))
            return item

    @router.post('/{knowledge_id}/review')
    def review_knowledge(knowledge_id: str, review: KnowledgeReview):
        store = get_store()
        with store.transaction():
            def rejected(code, message, status):
                store.record('knowledge_review_rejected', None, {'knowledge_id': knowledge_id,
                    'user': review.user, 'role': review.role, 'reason': code, 'expected_version': review.version})
                # Return rather than raise: failed attempts must commit their audit event.
                return JSONResponse(status_code=status, content={'code': code, 'message': message})
            if review.role != 'management':
                return rejected('role_not_allowed', 'Solo management puede revisar conocimiento', 403)
            repo = repository(store)
            item = latest(repo, store.simulated_date, store.environment_id).get(knowledge_id)
            if item is None:
                return rejected('knowledge_not_found', 'No existe conocimiento visible al corte', 404)
            if review.version != item.version:
                return rejected('obsolete_version', 'La versión del conocimiento cambió', 409)
            if item.kind not in ('inference', 'heuristic'):
                return rejected('immutable_observation', 'Los hechos observados no se convierten en heurísticas', 422)
            known = latest(repo, store.simulated_date, store.environment_id)
            for ref in review.evidence_refs:
                q = store.queries.get(ref)
                k = known.get(ref)
                if not (q and q.cutoff_date <= store.simulated_date or
                        k and k.kind in ('outcome', 'precedent') and k.status == 'observed'):
                    return rejected('invalid_evidence', 'La revisión requiere evidencia observable al corte', 422)
            updated = item.model_copy(deep=True)
            updated.version += 1
            updated.available_on = store.simulated_date
            updated.status = {'validate': 'validated', 'deprecate': 'deprecated', 'suspend': 'suspended'}[review.decision]
            updated.authority = 'validated' if review.decision == 'validate' else 'hypothesis'
            updated.expires_on = store.simulated_date + timedelta(days=90) if review.decision == 'validate' else None
            updated.evaluation = {'human_review': review.model_dump(mode='json')}
            updated.provenance.source_refs = list(dict.fromkeys([*updated.provenance.source_refs, *review.evidence_refs]))
            repo.append(updated)
            store.record('knowledge_reviewed', None, {'knowledge_id': knowledge_id, 'new_version': updated.version,
                                                     **review.model_dump(mode='json')})
            return updated

    return router


def analysis_router(get_store):
    router = APIRouter(tags=['agents'])

    @router.get('/alerts/{alert_id}/analyses/{analysis_id}')
    def analysis_detail(alert_id: str, analysis_id: str):
        store=get_store()
        with store.transaction():
            record=store.analyses.get(analysis_id)
            if record is None or record['alert_id']!=alert_id:
                raise HTTPException(404, ('analysis_not_found','No existe el análisis en este expediente'))
            return {'analysis_id':analysis_id, **record, 'contexts':store.contexts.get(analysis_id,[]),
                    'current':store.threads.get(alert_id)==analysis_id}
    return router

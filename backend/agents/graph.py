"""Orchestration graph (spec 2026-10-02): evidence, Analyst, verification, Strategist, decider, package and pause."""

import operator
import time
from types import SimpleNamespace
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime, timezone
from typing import Annotated, Any, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from agents import executor, roles
from agents.errors import AgentFailure
from agents.scenarios import SCENARIOS, Scenario
from agents.models import FAST_MODEL, REASON_MODEL, ClaudeClient, Response
from agents.policies import Excerpt, has_instructions, effective
from agents.policy_retrieval import recover
from agents.jev import JevClient, Evaluator, evaluate_proposal
from agents.memory import memory, text as memory_text
from agents.verifier import global_allowed, verify_analysis, verify_texts
from agents.plans import compose
from contracts.alert import Alert, Confidence, AlertStatus
from contracts.query import RecordedQuery
from contracts.package import (
    Claim, Alternative, Cause, GlobalConfidence, Decider, HumanDecision, DecisionPackage, BenefitEvaluation,
    OptionsEvaluation,
    ApplicablePolicy,
    Probability, DeciderSupplier, Recommendation, VerificationResult, DecisionType, Traces, Verification,
)
from core.store import Store

MAX_ATTEMPTS = 2
DECIDER_THRESHOLD = 0.7
LEVEL_VALUE = {"high": 0.85, "medium": 0.6, "low": 0.35}  # fixed translation of the confidence declared by the model
LOWER = {"high": "medium", "medium": "low", "low": "low"}
PROBABILITIES = ("action_probability", "meets_probability", "evidence_probability")


class GraphStatus(TypedDict, total=False):
    # JSON types only: Pydantic models are validated on the way in and out.
    alert_id: str
    thread: str
    queries: dict[str, dict[str, Any]]
    context_policies: list[dict[str, Any]]
    analysis: dict[str, Any] | None
    analyst_messages: list[dict[str, Any]]
    analysis_failures: list[str]
    analyst_attempts: int
    analysis_figures: int
    alternatives: list[dict[str, Any]]
    drafting: dict[str, Any] | None
    strategist_messages: list[dict[str, Any]]
    strategy_failures: list[str]
    strategist_attempts: int
    strategy_figures: int
    decider: dict[str, Any] | None
    use: Annotated[list[dict[str, Any]], operator.add]
    decision: dict[str, Any]
    result: dict[str, Any]


@dataclass
class Dependencies:
    claude: ClaudeClient
    store: Store
    evidence: Callable[[Alert, Scenario], list[RecordedQuery]]
    jev: Evaluator | None = None
    checkpointer: Any = None


def _use(response: Response) -> dict[str, Any]:
    return {"model": response.model, "input_tokens": response.input_tokens,
            "output_tokens": response.output_tokens, "cost_usd": response.cost_usd}


def _step(dep: Dependencies, name: str, function: Callable[[GraphStatus], dict[str, Any]]):
    """Publishes start, end or error of each node so the Detail view shows the agents working."""
    def node(status: GraphStatus) -> dict[str, Any]:
        base = {"alert_id": status["alert_id"], "node": name}
        dep.store.publish("agent_step", {**base, "status": "start"})
        start = time.perf_counter()
        try:
            if name in ('evidence','analyst','strategist','decider'):
                # No remote call holds the lock or an SQL transaction.
                with dep.store.transaction():
                    if dep.store.threads.get(status['alert_id']) != status['thread']:
                        raise AgentFailure('obsolete_analysis','El análisis fue reemplazado')
                output = function(status)
                with dep.store.transaction():
                    if dep.store.threads.get(status['alert_id']) != status['thread']:
                        raise AgentFailure('obsolete_analysis','El análisis fue reemplazado')
                    for type, data in output.pop('_events', []):
                        dep.store.record(type, status['alert_id'], data)
                    for q in output.pop('_queries', []):
                        dep.store.queries[q.query_id]=q
            else:
                with dep.store.transaction():
                    if dep.store.threads.get(status['alert_id']) != status['thread']:
                        raise AgentFailure('obsolete_analysis','El análisis fue reemplazado')
                    output = function(status)
        except Exception as error:
            dep.store.publish("agent_step", {**base, "status": "error", "detail": str(error)})
            raise
        dep.store.publish("agent_step", {**base, "status": "end",
                                             "duration_ms": round((time.perf_counter() - start) * 1000)})
        return output
    return node


def create_graph(dep: Dependencies):
    def alert_of(status: GraphStatus) -> Alert:
        return dep.store.alerts[status["alert_id"]]

    def scenario_of(status: GraphStatus) -> Scenario:
        a = alert_of(status)
        e = SCENARIOS[a.type]
        if 'context_policies' in status:
            return replace(e, policies=tuple(Excerpt(**{**p, 'valid_from': date.fromisoformat(p['valid_from'])})
                                               for p in status['context_policies']))
        return replace(e, policies=effective(e.policies, a.simulated_date))

    def queries_of(status: GraphStatus) -> dict[str, RecordedQuery]:
        return {q: RecordedQuery.model_validate(c) for q, c in status["queries"].items()}

    def alternatives_of(status: GraphStatus) -> list[Alternative]:
        return [Alternative.model_validate(a) for a in status["alternatives"]]

    def evidence(status: GraphStatus) -> dict[str, Any]:
        alert, scenario = alert_of(status), scenario_of(status)
        events=[]
        policies, trace = recover(alert, scenario.policies)
        if trace is not None:
            events.append(('retrieved_policies',trace))
        queries = dep.evidence(alert, replace(scenario, policies=policies))
        use = []
        investigate = getattr(dep.evidence, 'investigate', None)
        if alert_of(status).type == 'churning_customer' and investigate:
            auditor=SimpleNamespace(alerts=dict(dep.store.alerts),
                record=lambda type, aid, data:events.append((type,data)))
            additional, use = investigate(alert_of(status), queries, dep.claude, auditor)
            queries.extend(additional)
        return {"queries": {c.query_id: c.model_dump(mode="json") for c in queries}, "use": use,
                '_events':events, '_queries':queries,
                "context_policies": [{**asdict(p), 'valid_from': p.valid_from.isoformat()} for p in policies]}

    def analyst(status: GraphStatus) -> dict[str, Any]:
        alert = alert_of(status)
        messages = status.get("analyst_messages") or [{"role": "user", "content": roles.analyst_prompt(
            alert, scenario_of(status), list(queries_of(status).values()), dep.store.rejections(alert),
            memory_text(memory(dep.store, alert)[0]))}]
        if status.get("analysis_failures"):
            messages = roles.with_retry(messages, status.get("analysis"), status["analysis_failures"])
        base = {"analyst_messages": messages, "analyst_attempts": status.get("analyst_attempts", 0) + 1}
        try:
            response = dep.claude.structured(model=REASON_MODEL, system=roles.ANALYST_SYSTEM,
                                                messages=messages, schema=roles.analysis_schema(alert.type))
        except AgentFailure as failure:
            if failure.code != "invalid_response":
                raise
            return {**base, "analysis": None, "analysis_failures": [failure.message]}
        return {**base, "analysis": response.data.model_dump(mode='json'), "analysis_failures": [], "use": [_use(response)]}

    def verify_node_analysis(status: GraphStatus) -> dict[str, Any]:
        if status.get("analysis") is None:
            return {}  # the failures were already left by the Analyst
        total, failures = verify_analysis(status["analysis"], queries_of(status),
                                           [e.text for e in scenario_of(status).policies], strict=True)
        return {"analysis_failures": failures, "analysis_figures": total}

    def analysis_route(status: GraphStatus) -> str:
        if not status.get("analysis_failures"):
            return "strategist"
        return "analyst" if status.get("analyst_attempts", 0) < MAX_ATTEMPTS else "insufficient"

    def strategist(status: GraphStatus) -> dict[str, Any]:
        alert, scenario = alert_of(status), scenario_of(status)
        alternatives = scenario.alternatives(queries_of(status))
        if not alternatives:
            return {"alternatives": [], "drafting": None, "strategist_attempts": MAX_ATTEMPTS,
                    "strategy_failures": ["La política no permite acciones para este caso con la evidencia actual"]}
        messages = status.get("strategist_messages") or [{"role": "user", "content": roles.strategist_prompt(
            alert, scenario, status["analysis"], alternatives, dep.store.rejections(alert),
            memory_text(*memory(dep.store, alert)))}]
        if status.get("strategy_failures"):
            messages = roles.with_retry(messages, status.get("drafting"), status["strategy_failures"])
        base = {"alternatives": [a.model_dump(mode="json") for a in alternatives], "strategist_messages": messages,
                "strategist_attempts": status.get("strategist_attempts", 0) + 1}
        try:
            response = dep.claude.structured(
                model=REASON_MODEL, system=roles.STRATEGIST_SYSTEM, messages=messages,
                schema=roles.drafting_schema([a.action_id for a in alternatives],
                                               [a.action_id for a in alternatives if a.steps]))
        except AgentFailure as failure:
            if failure.code != "invalid_response":
                raise
            return {**base, "drafting": None, "strategy_failures": [failure.message]}
        drafting=response.data.model_dump()
        if drafting.get('plans'):
            try:
                alternatives=compose(alternatives,drafting['plans'])
                drafting['recommended_action']=alternatives[drafting['recommended_plan']].action_id
            except (ValueError,IndexError) as exc:
                return {**base,'drafting':None,'strategy_failures':[str(exc)],'use':[_use(response)]}
        else:
            alternatives=sorted(alternatives,key=lambda a:a.action_id!=drafting['recommended_action'])[:3]
        return {**base, 'alternatives':[a.model_dump(mode='json') for a in alternatives],
                "drafting": drafting, "strategy_failures": [], "use": [_use(response)]}

    def verify_node_strategy(status: GraphStatus) -> dict[str, Any]:
        drafting = status.get("drafting")
        if drafting is None:
            return {}
        allowed = global_allowed(
            queries_of(status), [e.text for e in scenario_of(status).policies],
            extra=[*(a["expected_impact"]["amount_cop"] for a in status["alternatives"]
                     if a["expected_impact"]["amount_cop"] is not None),
                   # The counts of the decision history were also seen by the Strategist.
                   *(n for h in memory(dep.store, alert_of(status))[1]
                     for n in (h.recommended, h.approved, h.edited, h.rejected, h.resolved, h.unresolved))])
        total, failures = verify_texts([drafting["summary"], *drafting["risks"]], allowed)
        return {"strategy_failures": [f"«{x}» no aparece en ninguna consulta, política ni impacto" for x in failures],
                "strategy_figures": total}

    def strategy_route(status: GraphStatus) -> str:
        if not status.get("strategy_failures"):
            return "decider"
        return "strategist" if status.get("strategist_attempts", 0) < MAX_ATTEMPTS else "insufficient"

    def decider(status: GraphStatus) -> dict[str, Any]:
        alert, alternatives = alert_of(status), alternatives_of(status)
        scenario = scenario_of(status)
        events=[]
        reason_fallback = None
        context, questions = (scenario.questions_jev(alternatives, queries_of(status))
                               if scenario.questions_jev else (None, None))
        if dep.jev:
            try:
                data = evaluate_proposal(dep.jev, alert, status['analysis'], alternatives, scenario.policies,
                                          context, questions)
                extra = data.pop('responses_extra', {})
                if questions:
                    data['options_evaluation'] = {
                        'supplier': 'jev', 'model': data['model'], 'danger_probability': extra.get('danger'),
                        'options': [{'action_id': a.action_id, 'success_probability': extra[f'success:{a.action_id}'],
                                      'risk_probability': extra[f'risk:{a.action_id}']} for a in alternatives]}
                return {'decider': data, 'use': [data['use']], '_events':[('jev_evaluated',data)]}
            except AgentFailure as failure:
                reason_fallback = failure.code
                events.append(('jev_fallback',{'code':failure.code}))
        prompt = roles.decider_prompt(alert, scenario, status["analysis"], alternatives, status["drafting"],
                                      context, questions)
        try:
            response = dep.claude.structured(
                model=FAST_MODEL, system=roles.DECIDER_SYSTEM, messages=[{"role": "user", "content": prompt}],
                schema=roles.decider_schema([a.action_id for a in alternatives], bool(questions)), max_tokens=2000)
        except AgentFailure as failure:
            return {"decider": None, '_events':[*events,('decider_unavailable',{'code':failure.code,'message':failure.message})]}
        data = response.data.model_dump()
        data['reason_fallback'] = reason_fallback
        evaluated = [data.get('danger_probability', 0), *(x for o in data.get('options', [])
                                                            for x in (o['success_probability'], o['risk_probability']))]
        if not all(0 <= data[p] <= 1 for p in PROBABILITIES) or not all(0 <= x <= 1 for x in evaluated):
            return {"decider": None, "use": [_use(response)], '_events':[*events,('decider_unavailable',{'code':'probabilities_outside_range'})]}
        if questions:
            data['options_evaluation'] = {'supplier': 'alternative', 'model': response.model,
                                            'danger_probability': data.pop('danger_probability'), 'options': data.pop('options')}
        return {"decider": data, "use": [_use(response)], '_events':events}

    def package(status: GraphStatus) -> dict[str, Any]:
        alert, scenario = alert_of(status), scenario_of(status)
        if alert.status != AlertStatus.in_analysis or alert.episode_status not in ('active', 'under_observation'):
            raise AgentFailure('obsolete_context', 'El episodio cambió durante la investigación')
        if alert.data_version and alert.simulated_date != dep.store.simulated_date:
            raise AgentFailure('obsolete_context', 'La fecha de corte cambió durante la investigación; vuelva a analizar')
        source = getattr(dep.evidence, 'source', None)
        if alert.data_version and source and source(alert.simulated_date).version != alert.data_version:
            raise AgentFailure('obsolete_context', 'Los datos cambiaron durante la investigación; vuelva a analizar')
        analysis, drafting, raw = status["analysis"], status["drafting"], status.get("decider")
        precedents, history = memory(dep.store, alert)
        suspicious = set(raw["excerpts_with_instructions"]) if raw else set()
        decider_response = None
        if raw:
            decider_response = Decider(
                supplier=raw.get('supplier', DeciderSupplier.alternative), action_id=raw["action_id"],
                confidence=raw.get('confidence'), probabilities=raw.get('probabilities', {}),
                model=raw.get('model'), reason_fallback=raw.get('reason_fallback'),
                probability=raw["action_probability"],
                meets_policy=Probability(value=raw["meets_policy"], probability=raw["meets_probability"]),
                sufficient_evidence=Probability(value=raw["sufficient_evidence"],
                                                  probability=raw["evidence_probability"]),
                urgency=raw["urgency"])
        recommended = drafting["recommended_action"]
        evaluation = OptionsEvaluation(**raw['options_evaluation']) if raw and raw.get('options_evaluation') else None
        discrepancy = decider_response is not None and (
            decider_response.action_id != recommended or decider_response.probability < DECIDER_THRESHOLD
            or not decider_response.meets_policy.value or not decider_response.sufficient_evidence.value
            # The evaluator does not confirm the danger flagged by the rule: the manager sees it as a discrepancy.
            or (evaluation is not None and evaluation.danger_probability is not None and evaluation.danger_probability < .5))
        level = analysis["cause"]["confidence"]
        global_level = LOWER[level] if decider_response is None or discrepancy else level
        use = status.get("use", [])
        figures = status.get("analysis_figures", 0) + status.get("strategy_figures", 0)
        package = DecisionPackage(
            alert_id=alert.alert_id,
            package_version=dep.store.packages[alert.alert_id].package_version + 1 if alert.alert_id in dep.store.packages else 1,
            cutoff_date=alert.simulated_date, data_version=alert.data_version,
            missing_evidence=analysis.get('missing_evidence', []), related_alerts=alert.related,
            summary=drafting["summary"],
            what_happened=analysis["what_happened"],
            cause=Cause(text=analysis["cause"]["text"],
                        status=analysis['cause'].get('status', 'hypothesis'),
                        confidence=Confidence(value=None if alert.type=='churning_customer' else LEVEL_VALUE[level], level=level, reason="Declarada por el Analista, no calibrada"),
                        query_ids=analysis["cause"]["query_ids"]),
            claims=[Claim(**a) for a in analysis["claims"]],
            applicable_policy=[ApplicablePolicy(code=e.code, section=e.section, excerpt=e.text,
                                                  version=e.version, valid_from=e.valid_from,
                                                  hash_document=e.fingerprint,
                                                  chunk_id=e.chunk_id,
                                                  flagged_suspicious=has_instructions(e.text) or e.chunk_id in suspicious)
                                for e in scenario.policies],
            alternatives=alternatives_of(status),
            recommendation=Recommendation(action_strategist_id=recommended, decider=decider_response,
                                        discrepancy=discrepancy,
                                        global_confidence=GlobalConfidence(value=None if alert.type=='churning_customer' else LEVEL_VALUE[global_level], level=global_level)),
            risks_and_assumptions=[*analysis["risks_and_assumptions"], *drafting["risks"]],
            applied_memory=dep.store.rejections(alert),
            precedents=precedents, actions_history=history,
            options_evaluation=evaluation,
            benefit_evaluation=BenefitEvaluation(**analysis["benefit_evaluation"])
                if analysis.get("benefit_evaluation") else None,
            verification=Verification(verified_figures=figures, result=VerificationResult.ok),
            traces=Traces(trace_id=f"local-{status['thread']}", models=sorted({u["model"] for u in use}),
                          prompt_version=roles.PROMPT_VERSION,
                          tokens=sum(u["input_tokens"] + u["output_tokens"] for u in use),
                          cost_usd=round(sum(u["cost_usd"] for u in use), 6)),
            created_at=datetime.now(timezone.utc),
        )
        dep.store.packages[alert.alert_id] = package
        dep.store.change_status(alert.alert_id, AlertStatus.proposal, "orchestrator")
        dep.store.record("generated_package", alert.alert_id, {
            "models": package.traces.models, "tokens": package.traces.tokens, "cost_usd": package.traces.cost_usd,
            "verified_figures": figures, "discrepancy": discrepancy})
        return {}

    def insufficient(status: GraphStatus) -> dict[str, Any]:
        failures = status.get("strategy_failures") or status.get("analysis_failures") or []
        dep.store.change_status(status["alert_id"], AlertStatus.insufficient_evidence, "orchestrator")
        dep.store.record("insufficient_evidence", status["alert_id"], {"failures": failures})
        return {}

    def approval(status: GraphStatus) -> dict[str, Any]:
        return {"decision": interrupt({"alert_id": status["alert_id"]})}

    def execute(status: GraphStatus) -> dict[str, Any]:
        alert = alert_of(status)
        decision = HumanDecision.model_validate(status["decision"])
        if decision.decision == DecisionType.reject:
            dep.store.remember_rejection(alert, decision.reason)
            dep.store.record("memorized_rejection", alert.alert_id, {"reason": decision.reason})
            return {"result": {"rejected": True}}
        alternative = next((a for a in dep.store.packages[alert.alert_id].alternatives if a.action_id == decision.action_id), None)
        parameters = decision.parameters or (alternative.parameters if alternative else {})
        try:
            if alternative is None:
                raise executor.ActionNotAllowed(f"La acción {decision.action_id} no está entre las alternativas")
            if decision.decision != DecisionType.approve or alert.status != AlertStatus.approved:
                raise executor.ActionNotAllowed('Se necesita una aprobación humana registrada')
            if parameters != alternative.parameters:
                raise executor.ActionNotAllowed('Los parámetros deben coincidir con la versión aprobada')
            executor.validate(alternative, parameters)
            if alert.data_version:
                package=dep.store.packages[alert.alert_id]
                if decision.decision != DecisionType.approve or decision.package_version != package.package_version:
                    raise executor.ActionNotAllowed('Se necesita aprobación de la versión vigente')
                if decision.role not in alternative.allowed_roles:
                    raise executor.ActionNotAllowed('Rol no permitido')
                if alert.episode_status not in ('active','under_observation') or package.cutoff_date != dep.store.simulated_date:
                    raise executor.ActionNotAllowed('Contexto obsoleto; vuelva a analizar')
                source=getattr(dep.evidence,'source',None)
                if source and source(dep.store.simulated_date).version != package.data_version:
                    raise executor.ActionNotAllowed('Datos modificados desde la aprobación')
        except executor.ActionNotAllowed as error:
            dep.store.change_status(alert.alert_id, AlertStatus.proposal, "guardrails")
            dep.store.record("blocked_action", alert.alert_id, {"action_id": decision.action_id, "reason": str(error)})
            return {"result": {"blocked": str(error)}}
        result = executor.execute(dep.store, alert, alternative, parameters, queries_of(status))
        result['approved_by'] = decision.user
        result['approver_role'] = decision.role
        result['parameters'] = parameters
        dep.store.change_status(alert.alert_id, AlertStatus.executed, "executor")
        dep.store.record("executed_action", alert.alert_id, result)
        return {"result": result}

    def execution_route(status: GraphStatus) -> str:
        return "approval" if "blocked" in status.get("result", {}) else END

    graph = StateGraph(GraphStatus)
    for name, function in [("evidence", evidence), ("analyst", analyst), ("verify_analysis", verify_node_analysis),
                            ("strategist", strategist), ("verify_strategy", verify_node_strategy),
                            ("decider", decider), ("package", package), ("insufficient", insufficient),
                            ("execute", execute)]:
        graph.add_node(name, _step(dep, name, function))
    graph.add_node("approval", approval)  # without _step: interrupt() propagates as a control exception
    graph.add_edge(START, "evidence")
    graph.add_edge("evidence", "analyst")
    graph.add_edge("analyst", "verify_analysis")
    graph.add_conditional_edges("verify_analysis", analysis_route, ["strategist", "analyst", "insufficient"])
    graph.add_edge("strategist", "verify_strategy")
    graph.add_conditional_edges("verify_strategy", strategy_route, ["decider", "strategist", "insufficient"])
    graph.add_edge("decider", "package")
    graph.add_edge("package", "approval")
    graph.add_edge("approval", "execute")
    graph.add_conditional_edges("execute", execution_route, ["approval", END])
    graph.add_edge("insufficient", END)
    # ponytail: in-memory checkpointer, lost on restart together with the store; Platform moves it to Postgres.
    return graph.compile(checkpointer=dep.checkpointer or InMemorySaver())

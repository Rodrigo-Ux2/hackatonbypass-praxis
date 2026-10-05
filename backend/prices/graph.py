"""Domain flow in LangGraph: evidence → analyst ⇄ verifier → strategy → verifier → pause.

    alert ─► [Evidence] ─► [Analyst] ─► [Verify] ─(fails, 1 retry)─► [Analyst]
                                               │ ok (or template after the retry)
                                               ▼
                                         [Strategy] ─► [Package + final verification] ─► pause: human decides

The agents backend can mount these nodes as a subgraph of the main graph (with its checkpointer);
`process()` runs them alone. `regenerate()` is the "go back one step": it repeats only the strategy with
new conditions from the human (maximum rise, target margin) and raises `package_version`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from contracts.alert import Alert, Confidence, ConfidenceLevel
from contracts.query import RecordedQuery
from contracts.package import (Claim, Alternative, Cause, GlobalConfidence, DecisionPackage, ApplicablePolicy,
                               Recommendation, VerificationResult, Traces)
from prices import actions, agents, config, policies
from prices.queries import Record


class Status(TypedDict, total=False):
    reg: Record
    alert: Alert
    constraints: dict
    external_texts: dict[str, str]
    version: int
    evidence: list[RecordedQuery]
    policies: list[ApplicablePolicy]
    analysis: dict
    analyst_engine: str
    attempts: int
    verification_error: str | None
    alternatives: list[Alternative]
    simulation: dict | None
    strategy: dict
    use: agents.Use
    package: DecisionPackage


def _level(v: float) -> ConfidenceLevel:
    return ConfidenceLevel.high if v >= 0.8 else ConfidenceLevel.medium if v >= 0.5 else ConfidenceLevel.low


def _claims(raw: list[dict]) -> list[Claim]:
    out = []
    for a in raw or []:
        try:
            out.append(Claim(text=a["text"], values=[float(v) for v in a.get("values", [])],
                                  query_id=a["query_id"]))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def evidence_node(s: Status) -> Status:
    return {"evidence": agents.collect_evidence(s["reg"], s["alert"]),
            "policies": policies.for_alert(s["alert"].type), "attempts": 0, "use": s.get("use") or agents.Use()}


def analyst_node(s: Status) -> Status:
    data = agents.data_for_model(s["alert"], s["evidence"], s["policies"])
    if s.get("external_texts"):
        data["external_text"] = s["external_texts"]
    output = agents.call(agents.SYSTEM_ANALYST, data, agents.TOOL_ANALYST, s["use"], s.get("verification_error"))
    if output:
        return {"analysis": output, "analyst_engine": config.REASONING_MODEL, "attempts": s["attempts"] + 1}
    return {"analysis": agents.template_analysis(s["alert"], s["evidence"]), "analyst_engine": "template",
            "attempts": s["attempts"] + 1}


def analysis_verify_node(s: Status) -> Status:
    a = s["analysis"]
    queries = {c.query_id: c for c in s["evidence"]}
    v = agents.verify([a.get("cause", ""), a.get("what_happened", "")] + list(a.get("risks_and_assumptions", [])),
                          _claims(a.get("claims")), queries,
                          extra=s["alert"].model_dump(mode="json"), policies=s["policies"])
    if v.result == VerificationResult.ok and _claims(a.get("claims")):
        return {"verification_error": None}
    error = "; ".join(v.unverified_figures[:5]) or "sin afirmaciones válidas"
    if s["analyst_engine"] != "template" and s["attempts"] >= 2:
        # Two attempts of the model failed: the template is used (also verified) and it is recorded
        template = agents.template_analysis(s["alert"], s["evidence"])
        template["risks_and_assumptions"] = template["risks_and_assumptions"] + [
            "El texto del analista se generó con plantilla porque el modelo no pasó el verificador de cifras"]
        return {"analysis": template, "analyst_engine": "template", "verification_error": None}
    return {"verification_error": error}


def _route_after_verify(s: Status) -> str:
    return "analyst" if s.get("verification_error") else "strategy"


def strategy_node(s: Status) -> Status:
    alternatives, sim = actions.build(s["reg"], s["alert"], s.get("constraints"))
    data = {"analysis": {k: s["analysis"].get(k) for k in ("cause", "what_happened", "claims")},
             "alternatives": [a.model_dump(mode="json") for a in alternatives]}
    output = agents.call(agents.SYSTEM_STRATEGIST, data, agents.TOOL_STRATEGIST, s["use"])
    ids = [a.action_id for a in alternatives]
    if (not output or output.get("action_strategist_id") not in ids
            or not set(output.get("alternatives_order", [])) <= set(ids)):
        output = agents.template_strategy(s["alert"], s["analysis"], alternatives)
        output["engine"] = "template"
    else:
        output["engine"] = config.REASONING_MODEL
        queries = {c.query_id: c for c in s["evidence"]}
        if sim:
            queries[sim["query_id"]] = s["reg"].queries[sim["query_id"]]
        v = agents.verify([output.get("summary", "")] + list(output.get("risks_and_assumptions", [])), [], queries,
                              extra=[s["alert"].model_dump(mode="json")] + [a.model_dump() for a in alternatives],
                              policies=s["policies"])
        if v.result != VerificationResult.ok:
            output = agents.template_strategy(s["alert"], s["analysis"], alternatives)
            output["engine"] = "template"
            output["risks_and_assumptions"] = ["El resumen se generó con plantilla porque el del modelo no pasó el verificador"]
    return {"alternatives": alternatives, "simulation": sim, "strategy": output}


def package_node(s: Status) -> Status:
    a, e, alert = s["analysis"], s["strategy"], s["alert"]
    reg = s["reg"]
    order = {aid: i for i, aid in enumerate(e["alternatives_order"])}
    alternatives = sorted(s["alternatives"], key=lambda x: order.get(x.action_id, 99))
    queries = {c.query_id: c for c in s["evidence"]}
    if s.get("simulation"):
        queries[s["simulation"]["query_id"]] = reg.queries[s["simulation"]["query_id"]]
    claims = _claims(a["claims"])
    risks = list(dict.fromkeys(a.get("risks_and_assumptions", []) + e.get("risks_and_assumptions", [])))
    suspicious = [p.chunk_id for p in s["policies"] if p.flagged_suspicious]
    if suspicious:
        risks.append(f"Extractos de política con instrucciones (se trataron como datos): {', '.join(suspicious)}")
    for origin, text in (s.get("external_texts") or {}).items():
        for reason in policies.suspicious(text):
            risks.append(f"Seguridad: el texto de {origin} {reason}; se ignoró como instrucción")
    risks += [f"Seguridad: {x}" for x in a.get("security_alerts", []) + e.get("security_alerts", [])]
    verification = agents.verify([a.get("cause", ""), a.get("what_happened", ""), e["summary"]]
                                     + list(e.get("risks_and_assumptions", [])), claims, queries,
                                     extra=[alert.model_dump(mode="json")] + [x.model_dump() for x in alternatives],
                                     policies=s["policies"])
    conf = float(min(max(a.get("cause_confidence", alert.confidence.value), 0), 1))
    use: agents.Use = s["use"]
    traces = None
    if use.models:
        traces = Traces(trace_id=agents.new_trace_id(), models=sorted(set(use.models)),
                        prompt_version=config.PROMPT_VERSION, tokens=use.input + use.output, cost_usd=use.cost_usd)
    package = DecisionPackage(
        alert_id=alert.alert_id, package_version=s.get("version", 1), summary=e["summary"], what_happened=a["what_happened"],
        cause=Cause(text=a["cause"], confidence=Confidence(value=conf, level=_level(conf), reason=alert.confidence.reason),
                    query_ids=sorted({x.query_id for x in claims} or {s["evidence"][0].query_id})),
        claims=claims, applicable_policy=s["policies"], alternatives=alternatives,
        recommendation=Recommendation(action_strategist_id=e["action_strategist_id"], decider=None, discrepancy=False,
                                    global_confidence=GlobalConfidence(value=conf, level=_level(conf))),
        risks_and_assumptions=risks, verification=verification, traces=traces, created_at=datetime.now(timezone.utc))
    return {"package": package}


def _build(complete: bool):
    g = StateGraph(Status)
    if complete:
        g.add_node("evidence", evidence_node)
        g.add_node("analyst", analyst_node)
        g.add_node("verify", analysis_verify_node)
    g.add_node("strategy", strategy_node)
    g.add_node("package", package_node)
    if complete:
        g.add_edge(START, "evidence")
        g.add_edge("evidence", "analyst")
        g.add_edge("analyst", "verify")
        g.add_conditional_edges("verify", _route_after_verify, {"analyst": "analyst", "strategy": "strategy"})
    else:
        g.add_edge(START, "strategy")
    g.add_edge("strategy", "package")
    g.add_edge("package", END)
    return g.compile()


GRAPH = _build(complete=True)
REGENERATE_GRAPH = _build(complete=False)


@dataclass
class Result:
    package: DecisionPackage
    queries: dict[str, RecordedQuery]

    @property
    def sufficient_evidence(self) -> bool:
        return self.package.verification.result == VerificationResult.ok


def _result(reg: Record, final: Status) -> Result:
    p = final["package"]
    ids = {q for x in p.claims for q in [x.query_id]} | set(p.cause.query_ids)
    ids |= {q for alt in p.alternatives for q in alt.expected_impact.query_ids}
    ids |= {c.query_id for c in final["evidence"]}
    return Result(p, {q: reg.queries[q] for q in sorted(ids) if q in reg.queries})


def process(reg: Record, alert: Alert, constraints: dict | None = None,
             external_texts: dict[str, str] | None = None) -> Result:
    """Investigates the alert and returns the Decision Package (the alert is ready to move to `proposal`)."""
    final = GRAPH.invoke({"reg": reg, "alert": alert, "constraints": constraints or {},
                          "external_texts": external_texts or {}, "version": 1}, {"recursion_limit": 20})
    return _result(reg, final)


def regenerate(reg: Record, alert: Alert, previous: DecisionPackage, constraints: dict[str, Any]) -> Result:
    """Go back to the strategy step with new conditions from the human; reuses evidence and analysis."""
    analysis = {"cause": previous.cause.text, "what_happened": previous.what_happened,
                "claims": [x.model_dump() for x in previous.claims], "cause_confidence": previous.cause.confidence.value,
                "risks_and_assumptions": previous.risks_and_assumptions, "security_alerts": []}
    status = {"reg": reg, "alert": alert, "constraints": constraints, "version": previous.package_version + 1,
              "evidence": agents.collect_evidence(reg, alert), "policies": previous.applicable_policy,
              "analysis": analysis, "use": agents.Use()}
    return _result(reg, REGENERATE_GRAPH.invoke(status))

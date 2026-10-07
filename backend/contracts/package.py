"""Decision Package and human decision contract (plan, section 6.2). Produced by the Orchestrator."""

from datetime import date, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from contracts.alert import Confidence, ConfidenceLevel
from contracts.agentic import DecisionOption, OptionType

PACKAGE_VERSION = "3.0"


class Cause(BaseModel):
    text: str
    confidence: Confidence
    query_ids: list[str] = Field(min_length=1)
    status: str = "hypothesis"


class Claim(BaseModel):
    source_kind: Literal['observation', 'prediction', 'simulation', 'hypothesis'] = 'observation'
    text: str
    values: list[float] = Field(description="Figures cited in the text, verified against the query")
    query_id: str
    references: list['MetricReference'] = []


class MetricReference(BaseModel):
    column: str
    row: int = Field(ge=0)
    value: float
    unit: str
    entity: str
    cutoff_date: date


class ApplicablePolicy(BaseModel):
    code: str
    section: str
    excerpt: str
    chunk_id: str
    flagged_suspicious: bool = False
    version: str = "3"
    valid_from: date = date(2026, 1, 1)
    hash_document: str | None = None


class ExpectedImpact(BaseModel):
    amount_cop: int | None = Field(default=None, ge=0, description="Null means not quantified, never an implicit zero")
    formula_id: str
    assumptions: list[str] = []
    query_ids: list[str] = Field(min_length=1)
    nature: str = "conditional_scenario"
    horizon_days: int | None = None


class ActionStep(BaseModel):
    step_id: str
    type: str
    description: str
    owner: str
    depends_of: list[str] = []


class Alternative(BaseModel):
    action_id: str
    description: str
    parameters: dict[str, Any] = {}
    expected_impact: ExpectedImpact
    allowed_by: str = Field(description="Catalog rule that enables the action")
    owner: str
    risks: list[str] = []
    steps: list[ActionStep] = []
    allowed_roles: list[str] = []
    constraints: list[str] = []
    components: list[str] = []
    consequences: dict[str, str] = {}


class DeciderSupplier(StrEnum):
    jev = "jev"
    alternative = "alternative"


class Urgency(StrEnum):
    high = "high"
    medium = "medium"
    low = "low"


class Probability(BaseModel):
    value: bool
    probability: float = Field(ge=0, le=1)


class Decider(BaseModel):
    supplier: DeciderSupplier
    action_id: str
    probability: float = Field(ge=0, le=1)
    meets_policy: Probability
    sufficient_evidence: Probability
    urgency: Urgency
    confidence: float | None = Field(default=None, ge=0, le=1)
    probabilities: dict[str, float] = {}
    model: str | None = None
    reason_fallback: str | None = None
    calibrated_in_domain: bool = False


class GlobalConfidence(BaseModel):
    value: float | None = Field(default=None, ge=0, le=1)
    level: ConfidenceLevel


class Recommendation(BaseModel):
    action_strategist_id: str
    decider: Decider | None = Field(default=None, description="Empty while the decider has not answered")
    discrepancy: bool
    global_confidence: GlobalConfidence


class VerificationResult(StrEnum):
    ok = "ok"
    insufficient_evidence = "insufficient_evidence"


class Verification(BaseModel):
    verified_figures: int = Field(ge=0)
    unverified_figures: list[str] = []
    result: VerificationResult


class Traces(BaseModel):
    trace_id: str
    models: list[str]
    prompt_version: str
    tokens: int = Field(ge=0)
    cost_usd: float = Field(ge=0)


class PreviousRejection(BaseModel):
    alert_id: str
    reason: str
    decided_at: datetime
    as_of: date | None = None
    environment_id: str | None = None


RejectionReason = Literal['incorrect_data', 'disproportionate_action', 'already_handled', 'policy_not_applicable',
                        'prefers_other_action', 'other']


class Precedent(BaseModel):
    """Management decision in a similar case and how it ended. Criterion for the agents, not a rule."""
    alert_id: str
    type: str
    entity: str
    severity: str
    proximity: Literal['same_case', 'same_entity', 'same_type']
    cutoff_date: date
    recommended_action: str | None = Field(None, description="What the Strategist recommended")
    decision: Literal['approved', 'edited', 'rejected']
    decided_action: str | None = None
    category_reason: RejectionReason | None = None
    reason: str | None = None
    changes: str | None = Field(None, description="What management changed when editing")
    result: str | None = Field(None, description="Latest result verification, if there has been one")


class ActionHistory(BaseModel):
    """What happened to an action when the Strategist recommended it in alerts of the same type."""
    action_id: str
    recommended: int = 0
    approved: int = 0
    edited: int = 0
    rejected: int = 0
    resolved: int = Field(0, description="Approved ones whose verification ended resolved")
    unresolved: int = 0


class BenefitEvaluation(BaseModel):
    """Analyst's judgment on whether an out-of-policy practice brought benefit. It is context, not a verdict."""
    classification: str = Field(description="only_bad_practice, apparent_benefit or not_conclusive")
    justification: str
    query_ids: list[str] = Field(min_length=1)
    modifies_result: bool = Field(default=False, description="Always false: the policy fixes result and measures")
    scope: str = ("Justificación para el gerente. No cambia el resultado del control ni las medidas que exige "
                    "la política; una comparación con pares no prueba que el descuento causara las ventas.")


class OptionEvaluation(BaseModel):
    action_id: str
    success_probability: float = Field(ge=0, le=1, description="Probability that the option resolves the case in time")
    risk_probability: float = Field(ge=0, le=1, description="Probability of a material risk for the business")


class OptionsEvaluation(BaseModel):
    """Evaluator's judgment (JEV or fallback) on the danger of the case and each option. It is not calibrated."""
    supplier: DeciderSupplier
    model: str | None = None
    danger_probability: float | None = Field(default=None, ge=0, le=1)
    options: list[OptionEvaluation] = []
    calibrated_in_domain: bool = False
    scope: str = ("Probabilidades del evaluador sobre la evidencia calculada; no están calibradas con resultados de "
                    "la empresa ni sustituyen las cifras de riesgo-beneficio de cada opción.")


class DecisionPackage(BaseModel):
    version_schema: str = PACKAGE_VERSION
    alert_id: str
    package_version: int = Field(default=1, ge=1)
    summary: str = Field(description="Level 1: a sentence in business language")
    what_happened: str
    cause: Cause | None = None
    claims: list[Claim] = []
    applicable_policy: list[ApplicablePolicy] = []
    alternatives: list[Alternative] = Field(default_factory=list)
    recommendation: Recommendation | None = None
    options: list[DecisionOption] = []
    recommended_option_id: str | None = None
    analysis_id: str | None = None
    context_version: int | None = None
    stop_reason: str = 'decision_ready'
    outcome_tracking: Literal['available', 'unavailable'] = 'unavailable'
    obligations: list[str] = []
    requires_reanalysis: bool = False
    risks_and_assumptions: list[str]
    applied_memory: list[PreviousRejection] = []
    precedents: list[Precedent] = Field(default=[], description="Similar cases seen by the Analyst and the Strategist")
    actions_history: list[ActionHistory] = []
    verification: Verification
    traces: Traces | None = Field(default=None, description="Empty in example data without a model")
    created_at: datetime
    missing_evidence: list[str] = []
    related_alerts: list[str] = []
    cutoff_date: date | None = None
    data_version: str | None = None
    policy_version: str = "kit-3"
    benefit_evaluation: BenefitEvaluation | None = None
    options_evaluation: OptionsEvaluation | None = None

    @model_validator(mode="after")
    def _recommendation_in_alternatives(self) -> "DecisionPackage":
        ids = {a.action_id for a in self.alternatives}
        if self.recommendation and self.recommendation.action_strategist_id not in ids:
            raise ValueError("action_strategist_id debe ser una de las alternativas")
        if not self.options and self.alternatives:
            self.options = [DecisionOption(option_id=a.action_id, decision_type=OptionType.ACT,
                action_id=a.action_id, rationale=a.description, parameters=a.parameters,
                evidence_refs=a.expected_impact.query_ids, allowed_roles=a.allowed_roles or ['management', 'receivables'])
                for a in self.alternatives]
            self.recommended_option_id = self.recommendation.action_strategist_id if self.recommendation else self.options[0].option_id
            self.requires_reanalysis = True
            self.version_schema = PACKAGE_VERSION
        if self.recommended_option_id and self.recommended_option_id not in {o.option_id for o in self.options}:
            raise ValueError('recommended_option_id debe estar en options')
        return self


class DecisionType(StrEnum):
    approve = "approve"
    edit = "edit"
    reject = "reject"
    request_more_analysis = 'request_more_analysis'


class HumanDecision(BaseModel):
    decision: DecisionType
    action_id: str | None = None
    option_id: str | None = None
    parameters: dict[str, Any] | None = None
    reason: str | None = None
    category_reason: RejectionReason | None = Field(None, description="Classification of the rejection; without it, it is recorded as other")
    user: str = Field(min_length=1)
    role: str = Field(min_length=1)
    package_version: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _fields_by_decision(self) -> "HumanDecision":
        if self.decision in (DecisionType.approve, DecisionType.edit) and not (self.action_id or self.option_id):
            raise ValueError("aprobar o editar requiere option_id")
        if self.decision == DecisionType.edit and not self.parameters:
            raise ValueError("editar requiere parametros")
        if self.decision == DecisionType.reject and len((self.reason or "").strip()) < 10:
            raise ValueError("rechazar requiere un motivo de al menos una frase")
        return self


class DecisionRequest(HumanDecision):
    """Public v3 request. HumanDecision also reads historical execution records."""
    package_version: int = Field(ge=1)

    @model_validator(mode='after')
    def public_fields(self):
        if self.action_id is not None:
            raise ValueError('La API v3 selecciona option_id, no action_id')
        if self.decision in (DecisionType.approve, DecisionType.edit) and not self.option_id:
            raise ValueError('Se requiere option_id')
        if self.decision == DecisionType.request_more_analysis and len((self.reason or '').strip()) < 10:
            raise ValueError('Explique qué información se debe investigar')
        return self

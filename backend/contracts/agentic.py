"""Versioned boundaries of the decision environment; no model or database dependencies."""
from datetime import date, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class OptionType(StrEnum):
    ACT = 'ACT'
    WAIT = 'WAIT'
    MONITOR = 'MONITOR'
    INVESTIGATE = 'INVESTIGATE'
    REQUEST_INFORMATION = 'REQUEST_INFORMATION'
    SIMULATE = 'SIMULATE'
    ESCALATE = 'ESCALATE'
    NO_ACTION = 'NO_ACTION'


class Provenance(BaseModel):
    origin: Literal['operational', 'synthetic_kit', 'fixture', 'simulation'] = 'synthetic_kit'
    environment_id: str
    source_refs: list[str] = []


class AnalyticalSignal(BaseModel):
    schema_version: str = '1.0'
    signal_id: str
    kind: Literal['observation', 'rule', 'statistical_signal', 'prediction', 'forecast']
    status: Literal['available', 'unavailable', 'experimental', 'out_of_distribution', 'stale', 'error']
    as_of: date
    data_cutoff: date | None = None
    training_cutoff: date | None = None
    method: str
    method_version: str | None = None
    target: str | None = None
    horizon_days: int | None = None
    value: Any = None
    calibrated: bool = False
    source_refs: list[str] = []
    limitations: list[str] = []


class ScenarioSpec(BaseModel):
    schema_version: str = '1.0'
    scenario_id: str
    as_of: date
    interventions: list[dict[str, Any]] = []
    assumptions: dict[str, Any] = {}
    objectives: list[str] = []


class ScenarioResult(BaseModel):
    schema_version: str = '1.0'
    scenario_id: str
    as_of: date
    status: Literal['completed', 'unavailable', 'error']
    outputs: dict[str, Any] = {}
    assumptions: dict[str, Any] = {}
    provenance: Provenance
    reason: str | None = None


class ApprovalDependency(BaseModel):
    name: str
    parameters: dict[str, Any]
    fingerprint: str


class DecisionOption(BaseModel):
    option_id: str
    decision_type: OptionType
    rationale: str
    action_id: str | None = None
    parameters: dict[str, Any] = {}
    evidence_refs: list[str] = []
    uncertainties: list[str] = []
    constraints: list[str] = []
    obligations: list[str] = []
    simulation_refs: list[str] = []
    allowed_roles: list[str]
    review_on: date | None = None
    offer_request: dict[str, Any] | None = None
    dependencies: list[ApprovalDependency] = []
    approval_fingerprint: str | None = None

    @model_validator(mode='after')
    def shape(self):
        if self.decision_type == OptionType.ACT and not self.action_id:
            raise ValueError('ACT requiere action_id')
        if self.decision_type != OptionType.ACT and self.action_id:
            raise ValueError('Solo ACT referencia una acción')
        if self.decision_type in (OptionType.WAIT, OptionType.MONITOR) and self.review_on is None:
            raise ValueError('Esperar o monitorizar requiere fecha de revisión')
        return self


class AgentBudget(BaseModel):
    max_llm_calls: int = Field(default=6, ge=0)
    max_jev_calls: int = Field(default=12, ge=0)
    max_tool_rounds: int = Field(default=4, ge=0)
    max_simulations: int = Field(default=5, ge=0)
    max_runtime_seconds: float = Field(default=180, gt=0)
    llm_calls: int = 0
    jev_calls: int = 0
    tool_rounds: int = 0
    simulations: int = 0
    # Anchor of the current run segment, rebased on every resume so that only active time counts.
    started_at: datetime
    elapsed_seconds: float = Field(default=0, ge=0)


class KnowledgeItem(BaseModel):
    schema_version: str = '1.0'
    knowledge_id: str
    version: int = Field(default=1, ge=1)
    kind: Literal['precedent', 'outcome', 'inference', 'heuristic']
    status: Literal['observed', 'provisional', 'validated', 'review_pending', 'suspended', 'deprecated']
    authority: Literal['observed', 'hypothesis', 'validated']
    claim: str
    scenario: str
    entity_id: str | None = None
    case_id: str | None = None
    action_id: str | None = None
    policy_version: str = 'kit-3'
    available_on: date
    valid_from: date
    expires_on: date | None = None
    provenance: Provenance
    rule_id: str | None = None
    population: dict[str, str] = {}
    payload: dict[str, Any] = {}
    contradicts: list[str] = []
    evaluation: dict[str, Any] = {}


class RetrievedKnowledge(BaseModel):
    item: KnowledgeItem
    rank: int
    retrieval_method: str = 'structured-v1'
    similarity: float | None = None


class OutcomeEvent(BaseModel):
    event_id: str
    case_id: str
    entity_id: str
    scenario: str
    action_id: str
    policy_version: str
    execution_date: date
    observed_on: date
    horizon_days: int
    metrics: dict[str, float]
    provenance: Provenance


class DecisionContext(BaseModel):
    model_config = ConfigDict(frozen=True)
    schema_version: str = '1.0'
    analysis_id: str
    context_version: int = Field(ge=1)
    case_id: str
    scenario: str
    as_of: date
    provenance: Provenance
    objectives: list[str] = ['protect_cash_flow', 'preserve_margin', 'maintain_service_level']
    observations: list[dict[str, Any]] = []
    analytical_signals: list[AnalyticalSignal] = []
    policies: list[dict[str, Any]] = []
    memory: list[RetrievedKnowledge] = []
    precedents: list[dict[str, Any]] = []
    action_history: list[dict[str, Any]] = []
    rejections: list[dict[str, Any]] = []
    scenario_results: list[ScenarioResult] = []
    unresolved_questions: list[str] = []
    contradictions: list[str] = []
    used_tools: list[str] = []
    budgets: AgentBudget


class KnowledgeReview(BaseModel):
    version: int = Field(ge=1)
    user: str = Field(min_length=1)
    role: str
    decision: Literal['validate', 'deprecate', 'suspend']
    reason: str = Field(min_length=10)
    evidence_refs: list[str] = Field(min_length=1)

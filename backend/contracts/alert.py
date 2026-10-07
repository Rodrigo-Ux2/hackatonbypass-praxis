"""Alert contract (plan, section 6.1). Produced by the Lookout."""

from datetime import date, datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

ALERT_VERSION = "2.1"


class AlertType(StrEnum):
    erosion_margin = "erosion_margin"
    growing_arrears = "growing_arrears"
    stockout_stock = "stockout_stock"
    discount_outside_policy = "discount_outside_policy"
    churning_customer = "churning_customer"
    price_outside_list = "price_outside_list"
    sale_below_cost = "sale_below_cost"
    cost_rise_without_adjustment = "cost_rise_without_adjustment"
    delayed_po = "delayed_po"
    receivables_concentration = "receivables_concentration"
    overdue_receivables = "overdue_receivables"
    over_credit_limit = "over_credit_limit"
    statistical_anomaly = "statistical_anomaly"


class EntityType(StrEnum):
    customer = "customer"
    sku = "sku"
    warehouse_sku = "warehouse_sku"
    line = "line"
    salesperson = "salesperson"
    supplier = "supplier"


class Severity(StrEnum):
    critical = "critical"
    high = "high"
    medium = "medium"
    low = "low"


class Inbox(StrEnum):
    inbox = "inbox"
    digest = "digest"


class AlertStatus(StrEnum):
    new = "new"
    in_analysis = "in_analysis"
    proposal = "proposal"
    insufficient_evidence = "insufficient_evidence"
    approved = "approved"
    rejected = "rejected"
    executed = "executed"
    resolved = "resolved"
    unresolved = "unresolved"
    error = "error"
    awaiting_review = 'awaiting_review'
    awaiting_input = 'awaiting_input'
    decision_recorded = 'decision_recorded'


class ImpactType(StrEnum):
    at_risk = "at_risk"
    recoverable = "recoverable"
    tied_up_capital = "tied_up_capital"
    realized_loss = "realized_loss"


class ConfidenceLevel(StrEnum):
    high = "high"
    medium = "medium"
    low = "low"


E = AlertStatus
# Allowed transitions of the life cycle. From any state it can move to `error`.
TRANSITIONS: dict[AlertStatus, frozenset[AlertStatus]] = {
    E.new: frozenset({E.in_analysis}),
    E.in_analysis: frozenset({E.proposal, E.insufficient_evidence}),
    E.proposal: frozenset({E.approved, E.rejected, E.in_analysis, E.awaiting_review, E.awaiting_input, E.decision_recorded}),
    E.approved: frozenset({E.executed, E.proposal}),
    E.executed: frozenset({E.resolved, E.unresolved}),
    E.insufficient_evidence: frozenset({E.in_analysis}),
    E.rejected: frozenset(),
    E.resolved: frozenset(),
    E.unresolved: frozenset(),
    E.error: frozenset({E.in_analysis}),
    E.awaiting_review: frozenset({E.in_analysis}),
    E.awaiting_input: frozenset({E.in_analysis}),
    E.decision_recorded: frozenset({E.in_analysis}),
}


def valid_transition(since: AlertStatus, to: AlertStatus) -> bool:
    return to == E.error or to in TRANSITIONS[since]


class Entity(BaseModel):
    entity_type: EntityType
    entity_id: str
    label: str = Field(description="Text to display; the interface may unmask names")


class Impact(BaseModel):
    amount_cop: int | None = Field(default=None, ge=0)
    impact_type: ImpactType
    formula_id: str
    query_ids: list[str] = Field(min_length=1)
    horizon_days: int | None = None
    assumptions: list[str] = []
    exposure_id: str | None = None


class Confidence(BaseModel):
    value: float | None = Field(default=None, ge=0, le=1)
    level: ConfidenceLevel
    reason: str
    nature: str = "uncalibrated_judgment"


class Metric(BaseModel):
    name: str
    value: float
    baseline: float | None = None
    unit: str
    threshold: str | None = None
    query_id: str


class PolicyRef(BaseModel):
    code: str = Field(description="FIN-POL-004, COM-POL-002 or OPE-POL-007")
    section: str


class Detector(BaseModel):
    detector_id: str
    detector_version: str


class StatusChange(BaseModel):
    status: AlertStatus
    actor: str
    at: datetime


class ManagerReport(BaseModel):
    """Notification for the manager: the code computes the facts; Claude only words them (or a template)."""
    headline: str
    what_happened: str
    who: str
    seriousness: str
    salesperson_contribution: str
    what_to_do: list[str]
    generated_by: Literal["claude", "template"]
    model: str | None = None
    generated_at: datetime
    attempted_drafting: bool = False
    verified_figures: int = 0
    cost_usd: float = 0
    query_ids: list[str] = []


class Alert(BaseModel):
    version_schema: str = ALERT_VERSION
    alert_id: str
    type: AlertType
    entity: Entity
    cause_key: str = Field(description="Deduplication key, e.g. supplier:PR08")
    grouped_alerts: int = Field(default=1, ge=1)
    title: str = Field(description="Sentence assembled from a template and query figures, not by the model")
    severity: Severity
    inbox: Inbox
    impact: Impact
    confidence: Confidence
    metrics: list[Metric]
    evidence_refs: list[str] = Field(min_length=1)
    policy_refs: list[PolicyRef] = []
    detector: Detector
    simulated_date: date
    status: AlertStatus
    statuses_history: list[StatusChange] = Field(min_length=1)
    created_at: datetime
    related: list[str] = []
    episode: str | None = None
    data_version: str | None = None
    closed_by_repurchase: bool = False
    episode_status: str = "active"
    reason_closure: str | None = None
    date_closure: date | None = None
    closure_query_ids: list[str] = []
    report: ManagerReport | None = Field(default=None, description="Mini report for the manager (below-cost sales)")

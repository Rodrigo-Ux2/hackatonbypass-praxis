"""Responses of the public API (plan, section 6.3)."""

from datetime import date, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from contracts.alert import Alert, Metric
from contracts.query import RecordedQuery
from contracts.package import DecisionPackage
from contracts.execution import SandboxExecution


class SimulationStatus(BaseModel):
    simulated_date: date
    start_date: date
    end_date: date


class ProgressResult(BaseModel):
    simulated_date: date
    created_alerts: list[str]


class AlertsList(BaseModel):
    total_in_risk_cop: int
    alerts: list[Alert]


class FollowUpResult(StrEnum):
    in_progress = "in_progress"
    resolved = "resolved"
    unresolved = "unresolved"


class ResultVerification(BaseModel):
    """Result verification of an executed alert, at 7, 30 or 60 simulated days after the execution."""
    horizon_days: int
    execution_date: date
    review_date: date
    result: FollowUpResult
    label: str = Field(description="Result label for learning, e.g. paid or did not pay")
    active_problem: bool = Field(description="The detector still fires on the review date")
    summary: str = Field(description="Sentence assembled from a template and query figures, not by the model")
    metrics: list[Metric]


class AlertDetail(BaseModel):
    alert: Alert
    package: DecisionPackage | None
    queries: list[RecordedQuery]
    verifications: list[ResultVerification] = []
    executions: list[SandboxExecution] = []


class LogEvent(BaseModel):
    sequence: int
    type: str
    alert_id: str | None
    data: dict[str, Any]
    at: datetime
    previous_fingerprint: str
    fingerprint: str
    legacy: bool = False   # written before the English translation: its hash cannot be recomputed


class Log(BaseModel):
    integrates: bool
    events: list[LogEvent]


class Error(BaseModel):
    code: str
    message: str
    detail: Any = None

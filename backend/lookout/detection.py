"""What a detector delivers: the cause to deduplicate, the evidence and how to build the alert with the assigned id."""

from collections.abc import Callable
from dataclasses import dataclass

from contracts.alert import Alert, Metric, PolicyRef, Severity, AlertType
from contracts.query import RecordedQuery


@dataclass(frozen=True)
class Merge:
    """If there is an open alert of this type and cause, the detection is added to it instead of creating another."""
    type: AlertType
    cause_key: str
    metrics: list[Metric]
    severity: Severity
    policy_refs: list[PolicyRef]


@dataclass(frozen=True)
class Detection:
    type: AlertType
    cause_key: str
    queries: list[RecordedQuery]
    assemble: Callable[[str], Alert]
    # An open alert with this type and cause already covers the case: the detection is discarded.
    suppressed_by: tuple[AlertType, str] | None = None
    merge: Merge | None = None

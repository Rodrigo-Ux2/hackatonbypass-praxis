"""Recorded query: the unit of evidence (plan, section 6.0)."""

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field


class RecordedQuery(BaseModel):
    query_id: str
    name: str = Field(description="Name of the catalog query, e.g. payment_days_trend")
    parameters: dict[str, Any]
    cutoff_date: date = Field(description="Simulated day with which it was executed")
    columns: list[str]
    rows: list[list[Any]]
    trimmed: bool = False
    sql_hash: str
    executed_at: datetime
    duration_ms: int | None = None

"""Observed usage: provider responses, separate from the decision packages."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ModelUsage(BaseModel):
    supplier: Literal['claude', 'jev']
    model: str
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0
    calls_without_rate: int = 0


class SupplierUsage(BaseModel):
    supplier: Literal['claude', 'jev']
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0
    calls_without_rate: int = 0
    models: list[ModelUsage] = Field(default_factory=list)


class AIUsage(BaseModel):
    suppliers: list[SupplierUsage]
    calls: int
    tokens: int
    cost_usd: float = Field(description="Estimate with the configured rates; excludes calls without a known rate.")
    calls_without_rate: int
    since: datetime | None
    until: datetime | None
    persistent: bool
    scope: str

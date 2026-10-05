"""New cost simulation. Unit net prices and gross profits in COP."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class PricingRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    sku: str = Field(min_length=1,max_length=32)
    new_cost: float = Field(gt=0)
    cutoff_date: date
    horizon_days: int = Field(default=28,ge=1,le=90)
    max_increase_pct: float = Field(default=30,ge=0,le=100)
    points_grid: int = Field(default=31,ge=3,le=101)
    reference_elasticity: float = Field(default=2.0,ge=0,le=6,
        description="Price elasticity (positive) assumed where the data do not show the simulated price")


class PriceScenario(BaseModel):
    price: float
    margin_pct: float
    model_demand: float = Field(description="Direct CatBoost output; flat outside the observed range")
    estimated_demand: float
    expected_gain: float
    meets_margin: bool
    keeps_gain: bool
    extrapolated: bool


class DemandCurve(BaseModel):
    observed_min_price: float
    observed_max_price: float
    historical_price_variation_pct: float
    model_elasticity: float | None
    reference_elasticity: float
    used_elasticity: float
    data_weight: float = Field(ge=0,le=1,description="Part of the elasticity used that comes from the model")
    monotonicity_adjustment: bool


class PricingConfidence(BaseModel):
    level: Literal['low','medium','high']
    indicator: float = Field(ge=0,le=1)
    nature: str = 'heuristic_not_calibrated_not_a_success_probability'
    reasons: list[str]


class PricingResult(BaseModel):
    version_schema: str = '1.0'
    sku: str
    cutoff_date: date
    horizon_days: int
    model_id: str
    data_sha256: str
    current_price: float
    current_list_price: float
    previous_cost: float
    new_cost: float
    recommended_price: float | None = Field(description="Only if the status is VIABLE")
    suggested_list_price: float | None
    evaluated_best_price: float | None = Field(description="Admissible price with the highest profit; described by increase_percentage, estimated_demand and estimated_gain")
    increase_percentage: float | None
    viable_min_price: float | None = Field(description="Lowest evaluated price that meets margin and historical profit")
    min_increase_viable_pct: float | None
    current_demand: float = Field(description="Horizon demand at the pace of the days with stock of the last 28")
    sold_units_28d: float
    current_price_model_demand: float
    estimated_demand: float | None
    demand_drop_pct: float | None
    current_gain: float
    gain_without_adjustment: float
    estimated_gain: float | None
    current_margin_pct: float
    margin_with_new_cost_pct: float
    min_margin_pct: float
    margin_drop_pp: float
    margin_deterioration: bool
    margin_min_price: float
    stock_current: float
    coverage_days: float | None
    censored_days_stock: int
    curve: DemandCurve
    status: Literal['VIABLE','INVIABLE']
    reason: str
    confidence: PricingConfidence
    warnings: list[str]
    scenarios: list[PriceScenario]
    assumptions: list[str]
    query_id: str | None = None

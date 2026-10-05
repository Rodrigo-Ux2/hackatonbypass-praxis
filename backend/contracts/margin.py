"""Margin control at the simulated day: lines (metricas.yaml), price reviews and off-list prices."""
from datetime import date as Date
from typing import Literal

from pydantic import BaseModel, Field


class MarginPoint(BaseModel):
    date: Date = Field(description="Last day of the 7-day window")
    margin_pct: float | None
    min_margin_pct: float | None
    sales_cop: int


class LineCause(BaseModel):
    episode: str
    component: str = Field(description="sku: the whole bridge of the cause's SKUs; discount_outside_policy: excess over the cap")
    contribution_pp: float
    part: float = Field(description="Fraction of the drop that this cause explains")
    alert_id: str | None = Field(default=None, description="Null for the cause watched by the discount control")


class MarginLine(BaseModel):
    line: str
    status: Literal['normal', 'drop', 'below_min', 'without_data']
    margin_7d_pct: float | None
    base_8_windows_pct: float | None
    drop_pp: float | None
    base_deviation_pp: float | None
    z: float | None = Field(description="Drop in baseline deviations; signal strength, not probability")
    margin_28d_pct: float | None
    projected_margin_pct: float | None = Field(description="Prices and 28-day volume with the current costs")
    min_margin_pct: float
    sales_7d_cop: int
    month_lost_margin_cop: int
    explained_part: float | None
    residue_pp: float | None = Field(description="Drop without a detected cause; if it does not exceed the threshold, the drop is explained")
    explanation_causes: list[LineCause]
    explained_by: str | None = Field(description="Alert of the main cause if the detected causes explain the drop")
    alert_id: str | None = Field(description="The line's own alert, if the drop has no detected cause")
    series: list[MarginPoint]


class ReviewSku(BaseModel):
    sku: str
    line: str | None
    previous_cost_cop: float
    new_cost_cop: float
    rise_pct: float
    current_list_cop: float | None
    reviewed_list: bool
    net_margin_before_pct: float | None
    now_net_margin_pct: float | None
    min_margin_pct: float | None
    month_lost_margin_cop: int
    lines_below_cost_from_rise: int


class PriceReview(BaseModel):
    supplier_id: str
    rise_date: Date
    deadline: Date
    status: Literal['on_time', 'overdue', 'reviewed']
    remaining_business_days: int
    max_rise_pct: float
    lines: list[str]
    month_lost_margin_cop: int
    sales_below_cost: int
    skus: list[ReviewSku]
    alert_id: str | None


class DriftCost(BaseModel):
    sku: str
    line: str
    supplier_id: str | None
    list_date: Date
    reference_cost_cop: float
    current_cost_cop: float
    cumulative_rise_pct: float
    current_list_cop: float
    list_margin_pct: float | None
    min_margin_pct: float
    month_lost_margin_cop: int


class PriceOutsideList(BaseModel):
    sku: str
    line: str
    unit_price_cop: float
    current_list_cop: float
    unit_cost_cop: float
    lines: int
    salespeople: str
    num_salespeople: int
    lines_below_cost: int
    leak_cop: int
    monthly_leak_cop: int
    since: Date
    until: Date
    alert_id: str | None


class MarginControl(BaseModel):
    cutoff_date: Date
    policy: list[str]
    drop_threshold_pp: float
    rise_threshold_pct: float
    business_days_term: int
    lines: list[MarginLine]
    reviews: list[PriceReview]
    drift: list[DriftCost]
    prices_outside_list: list[PriceOutsideList]

"""Weekly discount control (COM-POL-002): pass or fail per salesperson."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class SalespersonControl(BaseModel):
    salesperson_id: str
    region: str | None
    result: Literal['PASA', 'NO PASA']
    lines: int
    lines_outside_policy: int = Field(description="Effective discount over the applicable cap")
    lines_over_cap_without_approval: int
    lines_over_special_cap: int
    lines_below_cost: int = Field(description="Outside policy and also below cost")
    lines_below_cost_within_cap: int = Field(description="Below cost with an allowed discount: price or cost, not the salesperson's practice; reported without failing the week")
    price_lines_outside_list: int = Field(description="Outside policy with a unit price different from the list")
    approvable_lines: int = Field(description="Outside policy but within the cap with special approval")
    max_discount_pct: float | None
    discount_excess_cop: int
    loss_below_cost_cop: int
    net_sales_cop: int
    consecutive_weeks_not_passing: int
    loses_quote_authority: bool
    alert_id: str | None = None


class WeeklyControl(BaseModel):
    start_week: date
    end_week: date
    policy: list[str]
    consecutive_weeks_threshold: int
    pass_: int
    not_pass: int
    salespeople: list[SalespersonControl]

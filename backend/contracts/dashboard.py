"""Read-only management dashboard. Ratios are weighted; stock is a closing balance."""
from datetime import date
from typing import Literal

from pydantic import BaseModel

Granularity = Literal['day', 'week', 'month', 'quarter']


class DashboardPoint(BaseModel):
    start: date
    end: date
    active_customers: int
    sales_cop: float
    gross_profit_cop: float
    margin_pct: float | None
    stock_products: int | None
    stock_units: float | None
    inactive_products: int | None


class DashboardSummary(BaseModel):
    total_customers: int
    active_customers: int
    sales_cop: float
    gross_profit_cop: float
    margin_pct: float | None
    stock_products: int | None
    stock_units: float | None
    inactive_products: int | None
    inactive_stock_products: int | None
    inactive_stock_value_cop: float | None
    below_cost_loss_cop: float


class InactiveProduct(BaseModel):
    sku: str
    name: str
    line: str
    stock_units: float | None
    stock_value_cop: float | None
    last_sale: date | None


class DashboardOverview(BaseModel):
    cutoff_date: date
    start: date
    end: date
    history_start: date
    inactive_months: int
    inactive_since: date
    summary: DashboardSummary
    series: dict[Granularity, list[DashboardPoint]]
    inactive_products: list[InactiveProduct]
    notes: list[str]

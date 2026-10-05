"""Independent alert contract: monthly planning, in physical units."""
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field


class OrderReadjustment(BaseModel):
    po_id: str
    sku: str
    warehouse_id: str
    supplier_id: str
    expected_date: date
    action: Literal['keep', 'increase', 'reduce', 'cancel']
    current_quantity: int = Field(ge=0)
    recommended_quantity: int = Field(ge=0)
    difference_units: int
    reason: str


class InventoryMonth(BaseModel):
    month: str
    start: date
    end: date
    partial_period: bool
    forecast_demand: float = Field(ge=0)
    planned_demand_units: int = Field(ge=0)
    method: str
    current_inventory: float = Field(ge=0)
    projected_initial_inventory: float = Field(ge=0)
    pending_orders: int = Field(ge=0)
    days_stock_security: int = Field(ge=0)
    stock_security: int = Field(ge=0)
    net_need_units: float
    recommended_quantity_to_buy: int = Field(ge=0)
    new_order_quantity: int = Field(ge=0)
    total_quantity_to_receive_recommended: int = Field(ge=0)
    projected_final_inventory: float = Field(ge=0)
    orders_readjustments: list[OrderReadjustment]
    warnings: list[str]


class WarehouseSkuPlan(BaseModel):
    sku: str
    warehouse_id: str
    abc_class: str
    abc_class_source: str
    current_inventory: float = Field(ge=0)
    total_pending_orders: int = Field(ge=0)
    delayed_orders_units: int = Field(ge=0)
    months: list[InventoryMonth]
    orders_outside_plan: list[OrderReadjustment]


class ReplenishmentRow(BaseModel):
    sku: str
    warehouse_id: str
    line: str | None
    abc_class: str
    supplier_id: str | None
    status: Literal['critical', 'in_danger', 'delayed_po', 'below_min']
    stock: float
    demand_30d: float
    coverage_days: float | None
    min_coverage_days: int
    dispatch_pending_units: int
    projected_daily_demand: float
    demand_method: Literal['lightgbm', 'avg_outflows_30d']
    days_until_stockout: float | None
    estimated_stockout_date: date | None
    overdue_pos: int
    overdue_po: str | None
    supplier_overdue_po: str | None
    expected_date_overdue_po: date | None
    overdue_po_units: int
    next_arrival: date | None
    next_arrival_units: int
    days_without_stock_without_action: int
    sales_in_risk_cop: int
    margin_in_risk_cop: int
    ml_recommended_quantity: int | None
    alert_id: str | None = None
    inbox: str | None = None


class ReplenishmentControl(BaseModel):
    cutoff_date: date
    policy: list[str]
    coverages: dict[str, int]
    horizon_days: int
    trained_model_until: str | None = Field(description="LightGBM model used for demand; null if the 30-day average was used")
    rows: list[ReplenishmentRow]


class InventoryPlan(BaseModel):
    version: str = '1.0'
    cutoff_date: date
    demand_target: str
    trained_model_until: date
    requested_months: int
    coverage_policy: dict[str, int]
    applied_suppliers_evaluation: bool = False
    suppliers_context: list[dict[str, Any]]
    model_validation: dict[str, Any]
    warnings: list[str]
    results: list[WarehouseSkuPlan]

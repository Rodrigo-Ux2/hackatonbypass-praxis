"""Receivables control (FIN-POL-004) at the simulated day: aging, credit limit, concentration and payment trend."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

Bucket = Literal['on_time', '1_15', '16_30', '31_60', 'over_60']


class ReceivablesBucket(BaseModel):
    bucket: Bucket
    balance_cop: int = Field(description="Open balance of the invoices in the bucket; on_time is not yet due")
    invoices: int
    customers: int


class CustomerReceivables(BaseModel):
    customer_id: str
    segment: str
    open_balance_cop: int
    overdue_balance_cop: int
    max_overdue_days: int | None = Field(description="Days of the most overdue open invoice; negative if none is due")
    bucket: Bucket
    credit_limit_cop: int
    over_credit_limit: bool
    pct_total_overdue: float | None
    median_historical_payment_days: float | None = None
    median_recent_payment_days: float | None = None
    trend: bool = Field(False, description="The recent median exceeds 1.5 times the historical one (FIN-POL-004 section 5)")
    alert_ids: list[str] = []


class ReceivablesControl(BaseModel):
    cutoff_date: date
    total_overdue_cop: int
    customers_over_15: int = Field(description="Customers with an invoice more than 15 days overdue")
    customers_over_credit_limit: int
    customers_over_concentration: int = Field(description="Customers with more than 10% of the total overdue")
    trend_customers: int
    buckets: list[ReceivablesBucket]
    customers: list[CustomerReceivables] = Field(description="Customers with at least one FIN-POL-004 trigger or a receivables alert, from highest to lowest overdue")

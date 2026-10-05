"""Usefulness feedback kept separate from observed results and from causal attribution."""
from datetime import date as Date, datetime
from typing import Literal

from pydantic import BaseModel, Field


class InputFollowUp(BaseModel):
    date: Date
    type: Literal["contact", "observation", "result"]
    note: str = Field(min_length=10, max_length=2000)
    user: str = Field(min_length=1, max_length=100)


class FollowUp(InputFollowUp):
    follow_up_id: str
    alert_id: str
    recorded_at: datetime


class FollowUps(BaseModel):
    """Commercial record. The result at 7, 30 and 60 days lives in AlertDetail.verifications."""
    records: list[FollowUp] = []


class EpisodeClosure(BaseModel):
    reason: str = Field(min_length=10,max_length=2000)
    query_ids: list[str] = Field(min_length=1)
    user: str = Field(min_length=1,max_length=100)
    role: Literal['management','commercial','receivables']


class NotificationReview(BaseModel):
    user: str = Field(min_length=1, max_length=100)
    role: str = Field(min_length=1, max_length=40)
    note: str | None = Field(default=None, max_length=1000)
    generated_report_at: datetime | None = Field(default=None, description="Version of the report that the manager reviewed")


class TaskUpdate(BaseModel):
    status: Literal['realized','failed']
    date: Date
    note: str = Field(min_length=10,max_length=2000)
    user: str = Field(min_length=1,max_length=100)
    role: Literal['management','commercial','receivables','purchases']

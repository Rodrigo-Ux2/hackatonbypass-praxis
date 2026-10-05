from typing import Literal
from pydantic import BaseModel, Field, ConfigDict


class OfferLine(BaseModel):
    model_config = ConfigDict(extra='forbid')
    sku: str
    quantity: int = Field(gt=0, le=100000)
    discount_pct: float = Field(ge=0,lt=100)


class SimulatedAuthorization(BaseModel):
    authority: Literal['commercial_management','financial_direction']
    user: str = Field(min_length=1,max_length=100)
    reason: str = Field(min_length=10,max_length=1000)


class OfferRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    action_id: str
    package_version: int
    lines: list[OfferLine] = Field(min_length=1,max_length=10)
    cash: bool = False
    authorizations: list[SimulatedAuthorization] = []
    user: str = Field(min_length=1,max_length=100)
    role: Literal['management','commercial']

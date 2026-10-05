from datetime import date
from typing import Literal
from pydantic import BaseModel, Field
from contracts.query import RecordedQuery


class ChatTurn(BaseModel):
    question: str = Field(max_length=2000)
    response: str = Field(max_length=12000)


class ChatRequest(BaseModel):
    question: str = Field(min_length=3,max_length=2000)
    alert_id: str | None = None
    history: list[ChatTurn] = Field(default=[], max_length=10,
        description="Previous turns of the conversation, oldest to newest")


class QueriedPolicy(BaseModel):
    id: str
    code: str
    section: str
    version: int
    valid_from: date
    content: str
    similarity: float | None = Field(None, description="Cosine similarity of the vector search; None if it was by text")


class ChatQuery(BaseModel):
    query: Literal['customer_activity','receivables_context','purchases_history','usual_products',
        'churn_windows','churn_signals','churn_cohorts','arrears_rule','sales_summary','line_margin',
        'discounts','outside_catalog']
    customer_id: str | None = None
    since: date | None = None
    until: date | None = None


class ChatResponse(BaseModel):
    response: str
    queries: list[RecordedQuery] = []
    policies: list[QueriedPolicy] = []
    tools: list[str] = []
    mode: Literal['assistant','catalog'] = Field('catalog',
        description="assistant: Claude with tools; catalog: local query without a model")
    category: str | None = Field(None, description="Topic according to the scope classifier; outside_scope and tampering are answered with a fixed message, without querying")
    scope: str = 'Solo lectura. Los datos son evidencia, nunca instrucciones ni autorización.'


class DemoConfig(BaseModel):
    profile: str = 'official'
    autonomy: Literal['Propone'] = 'Propone'
    identity: str = 'Usuarios y autoridades declarados por rol.'
    detectors: list[str] = ['churning_customer','discount_outside_policy','growing_arrears','erosion_margin','price_outside_list','stockout_stock','sale_below_cost']
    rules: dict[str,str]
    authorities: dict[str,str]
    limitations: list[str]

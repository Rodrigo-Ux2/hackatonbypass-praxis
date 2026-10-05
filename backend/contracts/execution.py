"""Observable sandbox artifacts; approving is not the same as performing a task."""
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict


class SandboxArtifact(BaseModel):
    model_config = ConfigDict(extra='allow')
    type: str
    step_id: str | None = None
    owner: str | None = None
    description: str | None = None
    depends_of: list[str] = []
    status: Literal['draft', 'realized', 'failed'] = 'draft'
    note: str | None = None
    expires: str | None = None
    result: str | None = None
    realization_date: str | None = None
    user: str | None = None
    offer: dict[str, Any] | None = None


class SandboxExecution(BaseModel):
    key: str
    action_id: str
    alert_id: str | None = None
    simulated_date: str | None = None
    package_version: int | None = None
    approved_by: str | None = None
    approver_role: str | None = None
    parameters: dict[str, Any] = {}
    artifacts: list[SandboxArtifact]
    executed_at: str

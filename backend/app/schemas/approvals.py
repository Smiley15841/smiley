from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, Field

ApprovalStatus = Literal["pending", "approved", "rejected", "executed", "expired", "failed"]


class ApprovalCreate(BaseModel):
    action_type: str = Field(..., min_length=1, max_length=80)
    title: str = Field(..., min_length=1, max_length=200)
    description: str | None = None
    project_id: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    requested_by: str = "smiley"


class ApprovalDecision(BaseModel):
    decision: Literal["approved", "rejected"]
    decision_note: str | None = None


class ApprovalEditRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    payload: dict[str, Any] | None = None


class ApprovalOut(BaseModel):
    id: str
    user_id: str
    project_id: str | None = None
    action_type: str
    title: str
    description: str | None = None
    payload: dict[str, Any]
    payload_hash: str | None = None
    status: ApprovalStatus
    requested_by: str
    decision_note: str | None = None
    decided_at: datetime | None = None
    executed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

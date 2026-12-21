from datetime import date, datetime
from typing import Literal
from pydantic import BaseModel, Field

ProjectStatus = Literal["active", "on_hold", "blocked", "completed", "archived"]
ProjectPriority = Literal["low", "medium", "high", "critical"]
MilestoneStatus = Literal["pending", "in_progress", "completed", "blocked"]


class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str | None = None
    status: ProjectStatus = "active"
    priority: ProjectPriority = "medium"
    progress: int = Field(default=0, ge=0, le=100)
    target_date: date | None = None
    next_action: str | None = None
    blocker_reason: str | None = None


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    status: ProjectStatus | None = None
    priority: ProjectPriority | None = None
    progress: int | None = Field(default=None, ge=0, le=100)
    target_date: date | None = None
    next_action: str | None = None
    blocker_reason: str | None = None


class ProjectOut(BaseModel):
    id: str
    user_id: str
    name: str
    description: str | None = None
    status: ProjectStatus
    priority: ProjectPriority
    progress: int
    target_date: date | None = None
    next_action: str | None = None
    blocker_reason: str | None = None
    created_at: datetime
    updated_at: datetime


class MilestoneCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: str | None = None
    status: MilestoneStatus = "pending"
    due_date: date | None = None
    sort_order: int = 0


class MilestoneUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    status: MilestoneStatus | None = None
    due_date: date | None = None
    sort_order: int | None = None


class MilestoneOut(BaseModel):
    id: str
    user_id: str
    project_id: str
    title: str
    description: str | None = None
    status: MilestoneStatus
    due_date: date | None = None
    completed_at: datetime | None = None
    sort_order: int
    created_at: datetime
    updated_at: datetime

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field

TaskStatus = Literal["todo", "in_progress", "blocked", "done", "cancelled"]
TaskPriority = Literal["low", "medium", "high", "urgent"]


class TaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=240)
    description: str | None = None
    project_id: str | None = None
    milestone_id: str | None = None
    status: TaskStatus = "todo"
    priority: TaskPriority = "medium"
    due_at: datetime | None = None
    estimated_minutes: int | None = Field(default=None, ge=0)
    source: str = "manual"


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=240)
    description: str | None = None
    project_id: str | None = None
    milestone_id: str | None = None
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    due_at: datetime | None = None
    estimated_minutes: int | None = Field(default=None, ge=0)
    actual_minutes: int | None = Field(default=None, ge=0)


class TaskOut(BaseModel):
    id: str
    user_id: str
    project_id: str | None = None
    milestone_id: str | None = None
    title: str
    description: str | None = None
    status: TaskStatus
    priority: TaskPriority
    due_at: datetime | None = None
    estimated_minutes: int | None = None
    actual_minutes: int | None = None
    source: str
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

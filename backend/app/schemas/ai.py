from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field

MemorySourceType = Literal["note", "decision", "preference", "project", "task", "daily_log"]


class MemoryCreate(BaseModel):
    source_type: MemorySourceType = "note"
    source_id: str | None = None
    title: str = Field(..., min_length=1, max_length=200)
    content: str = Field(..., min_length=1, max_length=4000)
    tags: list[str] = Field(default_factory=list)


class MemoryOut(BaseModel):
    id: str
    user_id: str
    source_type: MemorySourceType
    source_id: str | None = None
    title: str
    content: str
    tags: list[str]
    created_at: datetime
    updated_at: datetime


class UsageLogOut(BaseModel):
    id: str
    provider: str
    model: str
    feature: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    created_at: datetime


class UsageSummaryOut(BaseModel):
    total_requests: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    recent_logs: list[UsageLogOut]


class ParseTaskRequest(BaseModel):
    instruction: str = Field(..., min_length=2, max_length=1000)


class ParsedTaskOut(BaseModel):
    title: str
    priority: Literal["low", "medium", "high", "urgent"] = "medium"
    due_at: str | None = None
    estimated_minutes: int | None = None
    project_id: str | None = None
    project_name: str | None = None
    reasoning: str
    provider: str
    model: str


class BriefingOut(BaseModel):
    log_date: str
    summary: str
    recommended_next_action: str
    open_tasks_count: int
    blocked_projects_count: int
    pending_approvals_count: int
    provider: str
    model: str


class CommandHistoryTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class CommandRequest(BaseModel):
    instruction: str = Field(..., min_length=1, max_length=2000)
    history: list[CommandHistoryTurn] = Field(default_factory=list)


class ToolStepOut(BaseModel):
    tool: str
    category: Literal["READ", "PREPARE", "EXECUTE"]
    ok: bool
    summary: str
    approval_id: str | None = None


class CommandResponseOut(BaseModel):
    reply: str
    steps: list[ToolStepOut] = Field(default_factory=list)
    approval_ids: list[str] = Field(default_factory=list)
    provider: str
    model: str

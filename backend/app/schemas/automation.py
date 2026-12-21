from datetime import date, datetime
from typing import Literal
from pydantic import BaseModel, Field

NotificationKind = Literal[
    "reminder", "overdue_task", "follow_up", "deadline", "conflict", "review"
]
NotificationSeverity = Literal["info", "warning", "urgent"]
ReviewType = Literal["daily", "weekly"]


class NotificationOut(BaseModel):
    id: str
    user_id: str
    kind: NotificationKind
    severity: NotificationSeverity
    title: str
    body: str
    entity_type: str | None = None
    entity_id: str | None = None
    is_read: bool
    scheduled_for: datetime | None = None
    created_at: datetime


class ReminderCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    body: str = ""
    scheduled_for: datetime | None = None
    severity: NotificationSeverity = "info"


class ScanResultOut(BaseModel):
    created_count: int
    overdue_tasks_found: int
    follow_ups_found: int
    notifications: list[NotificationOut]


class ReviewGenerateRequest(BaseModel):
    review_type: ReviewType = "weekly"


class ReviewOut(BaseModel):
    id: str
    user_id: str
    review_type: ReviewType
    period_start: date
    period_end: date
    completed_tasks_count: int
    overdue_tasks_count: int
    open_commitments_count: int
    summary: str
    highlights: list[str]
    next_focus: str | None = None
    generated_by: str
    created_at: datetime

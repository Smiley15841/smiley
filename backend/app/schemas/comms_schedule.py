from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field

MessageCategory = Literal["urgent", "needs_reply", "fyi", "newsletter", "other"]
CommitmentDirection = Literal["made_by_me", "owed_to_me"]
CommitmentStatus = Literal["open", "fulfilled", "overdue", "cancelled"]


class MessageOut(BaseModel):
    id: str
    user_id: str
    integration_id: str | None = None
    account_email: str | None = None
    provider: str
    external_id: str
    thread_id: str | None = None
    sender_name: str | None = None
    sender_email: str | None = None
    recipients: list[str] = []
    subject: str
    snippet: str | None = None
    body_text: str | None = None
    labels: list[str] = []
    is_unread: bool = False
    is_important: bool = False
    is_sent: bool = False
    ai_summary: str | None = None
    category: MessageCategory
    needs_reply: bool
    received_at: datetime | None = None


class SyncMessagesOut(BaseModel):
    synced_count: int
    categorized_with_ai: bool
    sync_mode: str = "full"
    history_id: str | None = None


class DraftReplyRequest(BaseModel):
    instructions: str | None = Field(default=None, max_length=500)


class DraftReplyOut(BaseModel):
    approval_id: str
    to_email: str
    subject: str
    body: str
    status: str


class CalendarEventOut(BaseModel):
    id: str
    integration_id: str | None = None
    account_email: str | None = None
    external_id: str
    title: str
    description: str | None = None
    start_at: datetime
    end_at: datetime
    location: str | None = None
    status: str
    response_status: str


class CalendarEventProposeRequest(BaseModel):
    integration_id: str | None = None
    action: Literal["create", "cancel"] = "create"
    title: str = Field(..., min_length=1, max_length=200)
    start_at: datetime | None = None
    end_at: datetime | None = None
    description: str | None = None
    location: str | None = None
    external_id: str | None = None


class ScheduleConflictOut(BaseModel):
    event_a_title: str
    event_b_title: str
    overlap_start: datetime
    overlap_end: datetime


class CommitmentCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=240)
    description: str | None = None
    direction: CommitmentDirection
    due_at: datetime | None = None
    source_ref: str | None = None


class CommitmentOut(BaseModel):
    id: str
    user_id: str
    title: str
    description: str | None = None
    direction: CommitmentDirection
    status: CommitmentStatus
    due_at: datetime | None = None
    source_ref: str | None = None
    created_at: datetime


class ScheduleOverviewOut(BaseModel):
    events: list[CalendarEventOut]
    conflicts: list[ScheduleConflictOut]
    commitments: list[CommitmentOut]

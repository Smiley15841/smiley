"""Smiley 2.0 Operator Task & Plan Orchestration API."""

from datetime import datetime, timezone
from typing import Any, Literal
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.ai.base import AIProviderNotConfiguredError
from app.ai.factory import get_ai_provider
from app.ai.orchestrator import (
    advance_operator_task,
    get_operator_task_detail,
    plan_operator_task,
)
from app.core.audit import record_activity
from app.core.auth import AuthenticatedUser, get_current_user
from app.core.config import Settings, get_settings

router = APIRouter(prefix="/api/v1/operator", tags=["operator"])


class OperatorTaskCreateRequest(BaseModel):
    instruction: str = Field(..., min_length=1, max_length=4000)
    execution_mode: Literal["visible", "background"] = "visible"
    project_id: str | None = None
    idempotency_key: str | None = Field(default=None, max_length=120)


@router.get("/tasks")
def list_operator_tasks(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> list[dict[str, Any]]:
    return (
        current_user.supabase.table("operator_tasks")
        .select("*")
        .order("created_at", desc=True)
        .limit(25)
        .execute()
        .data
        or []
    )


@router.post("/tasks", status_code=status.HTTP_201_CREATED)
async def create_operator_task(
    body: OperatorTaskCreateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    provider = get_ai_provider(settings)
    try:
        return await plan_operator_task(
            provider=provider,
            supabase=current_user.supabase,
            user_id=current_user.id,
            instruction=body.instruction,
            execution_mode=body.execution_mode,
            project_id=body.project_id,
            idempotency_key=body.idempotency_key,
        )
    except AIProviderNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/tasks/{task_id}")
def get_operator_task(
    task_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        return get_operator_task_detail(current_user.supabase, task_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/tasks/{task_id}/approve-plan")
async def approve_operator_task_plan(
    task_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat()
    current_user.supabase.table("approvals").update(
        {"status": "approved", "decided_at": now}
    ).eq("task_id", task_id).eq("approval_scope", "task").eq("status", "pending").execute()

    current_user.supabase.table("operator_tasks").update(
        {"status": "EXECUTING", "updated_at": now}
    ).eq("id", task_id).execute()

    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="operator_task",
        entity_id=task_id,
        action="operator.plan_approved",
        actor="user",
    )
    return await advance_operator_task(
        supabase=current_user.supabase, user_id=current_user.id, task_id=task_id
    )


@router.post("/tasks/{task_id}/pause")
def pause_operator_task(
    task_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    current_user.supabase.table("operator_tasks").update(
        {"status": "PAUSED", "updated_at": datetime.now(timezone.utc).isoformat()}
    ).eq("id", task_id).execute()
    return get_operator_task_detail(current_user.supabase, task_id)


@router.post("/tasks/{task_id}/resume")
async def resume_operator_task(
    task_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    current_user.supabase.table("operator_tasks").update(
        {"status": "EXECUTING", "updated_at": datetime.now(timezone.utc).isoformat()}
    ).eq("id", task_id).execute()
    return await advance_operator_task(
        supabase=current_user.supabase, user_id=current_user.id, task_id=task_id
    )


@router.post("/tasks/{task_id}/cancel")
def cancel_operator_task(
    task_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat()
    current_user.supabase.table("operator_tasks").update(
        {"status": "CANCELLED", "updated_at": now}
    ).eq("id", task_id).execute()
    current_user.supabase.table("desktop_commands").update(
        {"status": "cancelled", "completed_at": now}
    ).eq("task_id", task_id).eq("status", "pending").execute()
    return get_operator_task_detail(current_user.supabase, task_id)

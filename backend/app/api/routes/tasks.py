from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.audit import record_activity
from app.core.auth import AuthenticatedUser, get_current_user
from app.schemas.tasks import TaskCreate, TaskOut, TaskStatus, TaskUpdate

router = APIRouter(prefix="/api/v1", tags=["tasks"])


@router.get("/tasks", response_model=list[TaskOut])
def list_tasks(
    task_status: TaskStatus | None = Query(default=None, alias="status"),
    project_id: str | None = Query(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> list[TaskOut]:
    query = current_user.supabase.table("tasks").select("*").order("created_at", desc=True)
    if task_status is not None:
        query = query.eq("status", task_status)
    if project_id is not None:
        query = query.eq("project_id", project_id)
    res = query.execute()
    return [TaskOut(**row) for row in (res.data or [])]


@router.post("/tasks", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
def create_task(
    body: TaskCreate,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> TaskOut:
    payload = body.model_dump(mode="json", exclude_none=True)
    payload["user_id"] = current_user.id
    res = current_user.supabase.table("tasks").insert(payload).execute()
    rows = res.data or []
    if not rows:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to create task.")
    created = TaskOut(**rows[0])
    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="task",
        entity_id=created.id,
        action="task.created",
        details={"title": created.title, "priority": created.priority},
    )
    return created


@router.patch("/tasks/{task_id}", response_model=TaskOut)
def update_task(
    task_id: str,
    body: TaskUpdate,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> TaskOut:
    updates = body.model_dump(mode="json", exclude_none=True)
    if not updates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No fields provided to update.")
    if updates.get("status") == "done":
        updates["completed_at"] = datetime.now(timezone.utc).isoformat()
    elif "status" in updates and updates["status"] != "done":
        updates["completed_at"] = None

    res = (
        current_user.supabase.table("tasks")
        .update(updates)
        .eq("id", task_id)
        .execute()
    )
    rows = res.data or []
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found.")
    updated = TaskOut(**rows[0])
    action = "task.completed" if updated.status == "done" else "task.updated"
    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="task",
        entity_id=updated.id,
        action=action,
        details={"title": updated.title, "status": updated.status},
    )
    return updated


@router.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(
    task_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> None:
    res = current_user.supabase.table("tasks").delete().eq("id", task_id).execute()
    if not (res.data or []):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found.")
    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="task",
        entity_id=task_id,
        action="task.deleted",
    )

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.audit import record_activity
from app.core.auth import AuthenticatedUser, get_current_user
from app.schemas.projects import (
    MilestoneCreate,
    MilestoneOut,
    MilestoneUpdate,
    ProjectCreate,
    ProjectOut,
    ProjectStatus,
    ProjectUpdate,
)

router = APIRouter(prefix="/api/v1", tags=["projects"])


@router.get("/projects", response_model=list[ProjectOut])
def list_projects(
    project_status: ProjectStatus | None = Query(default=None, alias="status"),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> list[ProjectOut]:
    query = current_user.supabase.table("projects").select("*").order("created_at", desc=True)
    if project_status is not None:
        query = query.eq("status", project_status)
    res = query.execute()
    return [ProjectOut(**row) for row in (res.data or [])]


@router.post("/projects", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(
    body: ProjectCreate,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> ProjectOut:
    payload = body.model_dump(mode="json", exclude_none=True)
    payload["user_id"] = current_user.id
    res = current_user.supabase.table("projects").insert(payload).execute()
    rows = res.data or []
    if not rows:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to create project.")
    created = ProjectOut(**rows[0])
    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="project",
        entity_id=created.id,
        action="project.created",
        details={"name": created.name, "priority": created.priority},
    )
    return created


@router.patch("/projects/{project_id}", response_model=ProjectOut)
def update_project(
    project_id: str,
    body: ProjectUpdate,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> ProjectOut:
    updates = body.model_dump(mode="json", exclude_none=True)
    if not updates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No fields provided to update.")
    res = (
        current_user.supabase.table("projects")
        .update(updates)
        .eq("id", project_id)
        .execute()
    )
    rows = res.data or []
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    updated = ProjectOut(**rows[0])
    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="project",
        entity_id=updated.id,
        action="project.updated",
        details={"fields": list(updates.keys())},
    )
    return updated


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> None:
    res = current_user.supabase.table("projects").delete().eq("id", project_id).execute()
    if not (res.data or []):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="project",
        entity_id=project_id,
        action="project.deleted",
    )


@router.get("/projects/{project_id}/milestones", response_model=list[MilestoneOut])
def list_milestones(
    project_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> list[MilestoneOut]:
    res = (
        current_user.supabase.table("milestones")
        .select("*")
        .eq("project_id", project_id)
        .order("sort_order")
        .execute()
    )
    return [MilestoneOut(**row) for row in (res.data or [])]


@router.post(
    "/projects/{project_id}/milestones",
    response_model=MilestoneOut,
    status_code=status.HTTP_201_CREATED,
)
def create_milestone(
    project_id: str,
    body: MilestoneCreate,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> MilestoneOut:
    payload = body.model_dump(mode="json", exclude_none=True)
    payload["user_id"] = current_user.id
    payload["project_id"] = project_id
    res = current_user.supabase.table("milestones").insert(payload).execute()
    rows = res.data or []
    if not rows:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to create milestone.")
    created = MilestoneOut(**rows[0])
    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="milestone",
        entity_id=created.id,
        action="milestone.created",
        details={"project_id": project_id, "title": created.title},
    )
    return created


@router.patch("/milestones/{milestone_id}", response_model=MilestoneOut)
def update_milestone(
    milestone_id: str,
    body: MilestoneUpdate,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> MilestoneOut:
    updates = body.model_dump(mode="json", exclude_none=True)
    if not updates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No fields provided to update.")
    if updates.get("status") == "completed":
        updates["completed_at"] = datetime.now(timezone.utc).isoformat()
    res = (
        current_user.supabase.table("milestones")
        .update(updates)
        .eq("id", milestone_id)
        .execute()
    )
    rows = res.data or []
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Milestone not found.")
    updated = MilestoneOut(**rows[0])
    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="milestone",
        entity_id=updated.id,
        action="milestone.updated",
        details={"status": updated.status},
    )
    return updated

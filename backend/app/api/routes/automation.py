from datetime import date, datetime, timedelta, timezone
import json
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.ai.base import AIMessage
from app.ai.brain import _extract_json_object, _persist_usage
from app.ai.factory import get_ai_provider
from app.ai.memory import sanitize_for_external_provider
from app.core.audit import record_activity
from app.core.auth import AuthenticatedUser, get_current_user
from app.core.config import Settings, get_settings
from app.schemas.automation import (
    NotificationOut,
    ReminderCreate,
    ReviewGenerateRequest,
    ReviewOut,
    ScanResultOut,
)

router = APIRouter(prefix="/api/v1/automation", tags=["automation"])


@router.get("/notifications", response_model=list[NotificationOut])
def list_notifications(
    unread_only: bool = Query(default=False),
    limit: int = Query(default=40, ge=1, le=100),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> list[NotificationOut]:
    query = (
        current_user.supabase.table("notifications")
        .select("*")
        .order("created_at", desc=True)
        .limit(limit)
    )
    if unread_only:
        query = query.eq("is_read", False)
    res = query.execute()
    return [NotificationOut(**r) for r in (res.data or [])]


@router.post("/reminders", response_model=NotificationOut, status_code=status.HTTP_201_CREATED)
def create_reminder(
    body: ReminderCreate,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> NotificationOut:
    payload = body.model_dump(mode="json", exclude_none=True)
    payload["user_id"] = current_user.id
    payload["kind"] = "reminder"
    res = current_user.supabase.table("notifications").insert(payload).execute()
    rows = res.data or []
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create reminder.",
        )
    created = NotificationOut(**rows[0])
    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="notification",
        entity_id=created.id,
        action="reminder.created",
        details={"title": created.title},
    )
    return created


@router.patch("/notifications/{notification_id}/read", response_model=NotificationOut)
def mark_notification_read(
    notification_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> NotificationOut:
    res = (
        current_user.supabase.table("notifications")
        .update({"is_read": True})
        .eq("id", notification_id)
        .execute()
    )
    rows = res.data or []
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found."
        )
    return NotificationOut(**rows[0])


@router.post("/scan", response_model=ScanResultOut)
def run_followup_and_overdue_scan(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> ScanResultOut:
    """Scan tasks, commitments, and messages for overdue items and follow-ups."""
    now = datetime.now(timezone.utc)
    existing_unread = (
        current_user.supabase.table("notifications")
        .select("entity_type,entity_id")
        .eq("is_read", False)
        .execute()
        .data
        or []
    )
    unread_keys = {
        (r.get("entity_type"), r.get("entity_id"))
        for r in existing_unread
        if r.get("entity_id")
    }

    created: list[NotificationOut] = []
    overdue_count = 0
    followup_count = 0

    tasks = current_user.supabase.table("tasks").select("*").execute().data or []
    for t in tasks:
        if t.get("status") in ("done", "cancelled") or not t.get("due_at"):
            continue
        try:
            due = datetime.fromisoformat(str(t["due_at"]).replace("Z", "+00:00"))
        except ValueError:
            continue
        if due < now:
            overdue_count += 1
            if ("task", t["id"]) not in unread_keys:
                res = (
                    current_user.supabase.table("notifications")
                    .insert(
                        {
                            "user_id": current_user.id,
                            "kind": "overdue_task",
                            "severity": "urgent",
                            "title": f"Overdue task: {t['title']}",
                            "body": f"Due at {t['due_at']}",
                            "entity_type": "task",
                            "entity_id": t["id"],
                        }
                    )
                    .execute()
                )
                if res.data:
                    created.append(NotificationOut(**res.data[0]))
                    unread_keys.add(("task", t["id"]))

    commitments = current_user.supabase.table("commitments").select("*").execute().data or []
    for c in commitments:
        if c.get("status") != "open":
            continue
        followup_count += 1
        if ("commitment", c["id"]) not in unread_keys:
            direction_label = (
                "Commitment you owe" if c.get("direction") == "made_by_me" else "Waiting on reply"
            )
            res = (
                current_user.supabase.table("notifications")
                .insert(
                    {
                        "user_id": current_user.id,
                        "kind": "follow_up",
                        "severity": "warning",
                        "title": f"{direction_label}: {c['title']}",
                        "body": "Open commitment requires follow-up or completion.",
                        "entity_type": "commitment",
                        "entity_id": c["id"],
                    }
                )
                .execute()
            )
            if res.data:
                created.append(NotificationOut(**res.data[0]))
                unread_keys.add(("commitment", c["id"]))

    messages = (
        current_user.supabase.table("messages")
        .select("*")
        .eq("needs_reply", True)
        .execute()
        .data
        or []
    )
    for m in messages:
        followup_count += 1
        if ("message", m["id"]) not in unread_keys:
            res = (
                current_user.supabase.table("notifications")
                .insert(
                    {
                        "user_id": current_user.id,
                        "kind": "follow_up",
                        "severity": "warning",
                        "title": f"Reply needed: {m.get('subject') or 'Message'}",
                        "body": f"From {m.get('sender_name') or m.get('sender_email') or 'Unknown'}",
                        "entity_type": "message",
                        "entity_id": m["id"],
                    }
                )
                .execute()
            )
            if res.data:
                created.append(NotificationOut(**res.data[0]))
                unread_keys.add(("message", m["id"]))

    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="automation",
        action="automation.scan_completed",
        actor="smiley",
        details={
            "created_count": len(created),
            "overdue_tasks_found": overdue_count,
            "follow_ups_found": followup_count,
        },
    )

    return ScanResultOut(
        created_count=len(created),
        overdue_tasks_found=overdue_count,
        follow_ups_found=followup_count,
        notifications=created,
    )


@router.get("/reviews", response_model=list[ReviewOut])
def list_reviews(
    limit: int = Query(default=10, ge=1, le=50),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> list[ReviewOut]:
    res = (
        current_user.supabase.table("reviews")
        .select("*")
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
    )
    return [ReviewOut(**r) for r in (res.data or [])]


@router.post("/reviews/generate", response_model=ReviewOut, status_code=status.HTTP_201_CREATED)
async def generate_review(
    body: ReviewGenerateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> ReviewOut:
    today = date.today()
    period_start = today if body.review_type == "daily" else today - timedelta(days=6)
    period_end = today
    now = datetime.now(timezone.utc)

    tasks = current_user.supabase.table("tasks").select("*").execute().data or []
    projects = current_user.supabase.table("projects").select("*").execute().data or []
    commitments = current_user.supabase.table("commitments").select("*").execute().data or []

    completed = [t for t in tasks if t.get("status") == "done"]
    overdue = []
    for t in tasks:
        if t.get("status") not in ("done", "cancelled") and t.get("due_at"):
            try:
                if datetime.fromisoformat(str(t["due_at"]).replace("Z", "+00:00")) < now:
                    overdue.append(t)
            except ValueError:
                pass
    open_commitments = [c for c in commitments if c.get("status") == "open"]
    blocked_projects = [p for p in projects if p.get("status") == "blocked"]

    summary = (
        f"{body.review_type.capitalize()} review ({period_start} to {period_end}): "
        f"{len(completed)} completed tasks, {len(overdue)} overdue tasks, "
        f"{len(open_commitments)} open commitments, and {len(blocked_projects)} blocked projects."
    )
    highlights = [t["title"] for t in completed[:5]]
    next_focus = (
        f"Resolve overdue task: {overdue[0]['title']}"
        if overdue
        else f"Unblock project: {blocked_projects[0]['name']}"
        if blocked_projects
        else "Maintain steady progress on active projects."
    )
    generated_by = "system"

    provider = get_ai_provider(settings)
    if provider.is_configured():
        try:
            context_obj = {
                "review_type": body.review_type,
                "completed_titles": [sanitize_for_external_provider(t["title"]) for t in completed[:10]],
                "overdue_titles": [sanitize_for_external_provider(t["title"]) for t in overdue[:10]],
                "blocked_projects": [p["name"] for p in blocked_projects],
                "open_commitments": len(open_commitments),
            }
            resp = await provider.generate(
                [
                    AIMessage(
                        role="system",
                        content=(
                            "Write a factual productivity review JSON object with keys: "
                            "summary (2-3 sentences), highlights (array of short strings), "
                            "next_focus (1 sentence). Never invent completed work."
                        ),
                    ),
                    AIMessage(role="user", content=json.dumps(context_obj)),
                ],
                temperature=0.2,
            )
            _persist_usage(
                current_user.supabase, current_user.id, f"{body.review_type}_review", resp.usage
            )
            parsed = _extract_json_object(resp.content)
            summary = str(parsed.get("summary") or summary)
            if isinstance(parsed.get("highlights"), list):
                highlights = [str(h) for h in parsed["highlights"][:5]]
            next_focus = str(parsed.get("next_focus") or next_focus)
            generated_by = resp.usage.provider
        except Exception:
            pass

    res = (
        current_user.supabase.table("reviews")
        .insert(
            {
                "user_id": current_user.id,
                "review_type": body.review_type,
                "period_start": period_start.isoformat(),
                "period_end": period_end.isoformat(),
                "completed_tasks_count": len(completed),
                "overdue_tasks_count": len(overdue),
                "open_commitments_count": len(open_commitments),
                "summary": summary,
                "highlights": highlights,
                "next_focus": next_focus,
                "generated_by": generated_by,
            }
        )
        .execute()
    )
    rows = res.data or []
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save review.",
        )
    created = ReviewOut(**rows[0])
    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="review",
        entity_id=created.id,
        action="review.generated",
        actor="smiley",
        details={"review_type": created.review_type, "generated_by": generated_by},
    )
    return created

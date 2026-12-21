from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core.auth import AuthenticatedUser, get_current_user

router = APIRouter(prefix="/api/v1/analytics", tags=["analytics"])

PRIORITY_RANK = {"urgent": 0, "high": 1, "medium": 2, "low": 3}


class ProductivityAnalyticsOut(BaseModel):
    total_tasks: int
    completed_tasks: int
    overdue_tasks: int
    completion_rate_pct: int
    total_estimated_minutes: int
    total_actual_minutes: int
    active_projects: int
    blocked_projects: int
    workload_status: str


class RecommendedSlotOut(BaseModel):
    task_id: str
    task_title: str
    priority: str
    estimated_minutes: int
    suggested_start: datetime
    suggested_end: datetime


class ScheduleOptimizeOut(BaseModel):
    sleep_window_protected: str
    recommended_slots: list[RecommendedSlotOut]
    unscheduled_count: int


@router.get("/productivity", response_model=ProductivityAnalyticsOut)
def get_productivity_analytics(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> ProductivityAnalyticsOut:
    now = datetime.now(timezone.utc)
    tasks = current_user.supabase.table("tasks").select("*").execute().data or []
    projects = current_user.supabase.table("projects").select("status").execute().data or []

    total = len(tasks)
    completed = sum(1 for t in tasks if t.get("status") == "done")
    overdue = 0
    est_sum = 0
    act_sum = 0

    for t in tasks:
        if t.get("estimated_minutes"):
            est_sum += int(t["estimated_minutes"])
        if t.get("actual_minutes"):
            act_sum += int(t["actual_minutes"])
        if t.get("status") not in ("done", "cancelled") and t.get("due_at"):
            try:
                due = datetime.fromisoformat(str(t["due_at"]).replace("Z", "+00:00"))
                if due.tzinfo is None:
                    due = due.replace(tzinfo=timezone.utc)
                if due < now:
                    overdue += 1
            except ValueError:
                pass

    rate = int(round((completed / total) * 100)) if total > 0 else 0
    active_proj = sum(1 for p in projects if p.get("status") == "active")
    blocked_proj = sum(1 for p in projects if p.get("status") == "blocked")

    open_count = total - completed
    if overdue >= 3 or open_count >= 12:
        workload = "overloaded"
    elif open_count >= 5:
        workload = "focused"
    else:
        workload = "balanced"

    return ProductivityAnalyticsOut(
        total_tasks=total,
        completed_tasks=completed,
        overdue_tasks=overdue,
        completion_rate_pct=rate,
        total_estimated_minutes=est_sum,
        total_actual_minutes=act_sum,
        active_projects=active_proj,
        blocked_projects=blocked_proj,
        workload_status=workload,
    )


@router.post("/schedule-optimize", response_model=ScheduleOptimizeOut)
def optimize_schedule(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> ScheduleOptimizeOut:
    """Recommend realistic task time-blocks avoiding calendar conflicts and sleep hours (22:30-06:30)."""
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    tasks = current_user.supabase.table("tasks").select("*").execute().data or []
    events = current_user.supabase.table("calendar_events").select("*").execute().data or []

    open_tasks = [t for t in tasks if t.get("status") not in ("done", "cancelled")]
    open_tasks.sort(
        key=lambda t: (
            PRIORITY_RANK.get(str(t.get("priority", "medium")).lower(), 2),
            str(t.get("due_at") or "9999-12-31"),
        )
    )

    busy_windows: list[tuple[datetime, datetime]] = []
    for ev in events:
        if ev.get("status") == "cancelled" or ev.get("response_status") == "declined":
            continue
        try:
            st = datetime.fromisoformat(str(ev["start_at"]).replace("Z", "+00:00"))
            en = datetime.fromisoformat(str(ev["end_at"]).replace("Z", "+00:00"))
            if st.tzinfo is None:
                st = st.replace(tzinfo=timezone.utc)
            if en.tzinfo is None:
                en = en.replace(tzinfo=timezone.utc)
            busy_windows.append((st, en))
        except (ValueError, KeyError):
            pass

    cursor = now + timedelta(minutes=15)
    horizon = now + timedelta(hours=36)
    recommended: list[RecommendedSlotOut] = []

    for t in open_tasks[:8]:
        dur = max(15, int(t.get("estimated_minutes") or 30))
        placed = False
        while cursor + timedelta(minutes=dur) <= horizon:
            # Protect sleep hours 22:30 - 06:30 UTC
            if cursor.hour >= 23 or cursor.hour < 6 or (cursor.hour == 22 and cursor.minute >= 30):
                next_day = (cursor + timedelta(days=1)).replace(hour=6, minute=30) if cursor.hour >= 22 else cursor.replace(hour=6, minute=30)
                cursor = next_day
                continue

            slot_end = cursor + timedelta(minutes=dur)
            conflict = next((b for b in busy_windows if cursor < b[1] and slot_end > b[0]), None)
            if conflict:
                cursor = conflict[1] + timedelta(minutes=10)
                continue

            recommended.append(
                RecommendedSlotOut(
                    task_id=str(t["id"]),
                    task_title=str(t["title"]),
                    priority=str(t.get("priority", "medium")),
                    estimated_minutes=dur,
                    suggested_start=cursor,
                    suggested_end=slot_end,
                )
            )
            busy_windows.append((cursor, slot_end))
            cursor = slot_end + timedelta(minutes=10)
            placed = True
            break

        if not placed:
            break

    return ScheduleOptimizeOut(
        sleep_window_protected="22:30 – 06:30",
        recommended_slots=recommended,
        unscheduled_count=max(0, len(open_tasks) - len(recommended)),
    )

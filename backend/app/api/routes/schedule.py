from datetime import datetime, timezone
import hashlib
import json
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.audit import record_activity
from app.core.auth import AuthenticatedUser, get_current_user
from app.core.config import Settings, get_settings
from app.integrations.google_api import fetch_calendar_events, get_valid_google_access_token
from app.schemas.comms_schedule import (
    CalendarEventOut,
    CalendarEventProposeRequest,
    CommitmentCreate,
    CommitmentOut,
    ScheduleConflictOut,
    ScheduleOverviewOut,
)

router = APIRouter(prefix="/api/v1", tags=["schedule"])


def detect_overlaps(events: list[CalendarEventOut]) -> list[ScheduleConflictOut]:
    active = [e for e in events if e.status != "cancelled" and e.response_status != "declined"]
    ordered = sorted(active, key=lambda e: e.start_at)
    conflicts: list[ScheduleConflictOut] = []
    for i in range(len(ordered) - 1):
        curr = ordered[i]
        nxt = ordered[i + 1]
        if nxt.start_at < curr.end_at:
            conflicts.append(
                ScheduleConflictOut(
                    event_a_title=curr.title,
                    event_b_title=nxt.title,
                    overlap_start=nxt.start_at,
                    overlap_end=min(curr.end_at, nxt.end_at),
                )
            )
    return conflicts


@router.get("/schedule", response_model=ScheduleOverviewOut)
def get_schedule_overview(
    integration_id: str | None = Query(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> ScheduleOverviewOut:
    ev_query = current_user.supabase.table("calendar_events").select("*").order("start_at").limit(50)
    if integration_id:
        ev_query = ev_query.eq("integration_id", integration_id)
    ev_rows = ev_query.execute().data or []
    events = [CalendarEventOut(**r) for r in ev_rows]

    com_rows = (
        current_user.supabase.table("commitments")
        .select("*")
        .order("created_at", desc=True)
        .limit(50)
        .execute()
        .data
        or []
    )
    commitments = [CommitmentOut(**r) for r in com_rows]
    return ScheduleOverviewOut(
        events=events,
        conflicts=detect_overlaps(events),
        commitments=commitments,
    )


@router.post("/schedule/sync", response_model=list[CalendarEventOut])
async def sync_google_calendar(
    integration_id: str | None = Query(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> list[CalendarEventOut]:
    integ_query = (
        current_user.supabase.table("integrations")
        .select("id,account_email,status")
        .eq("provider", "google")
    )
    if integration_id:
        integ_query = integ_query.eq("id", integration_id)
    integ_rows = [r for r in (integ_query.execute().data or []) if r.get("status") == "connected"]
    if not integ_rows:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No connected Google account found.",
        )

    saved: list[CalendarEventOut] = []
    for integ in integ_rows:
        acct_id = str(integ["id"])
        acct_email = integ.get("account_email")
        try:
            access_token = await get_valid_google_access_token(
                current_user.supabase, settings, integration_id=acct_id
            )
            raw_events = await fetch_calendar_events(access_token, days_ahead=7)
        except RuntimeError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to fetch Google Calendar events.",
            ) from exc

        for ev in raw_events:
            record = {
                "user_id": current_user.id,
                "integration_id": acct_id,
                "account_email": acct_email,
                **ev,
            }
            existing = (
                current_user.supabase.table("calendar_events")
                .select("id")
                .eq("external_id", ev["external_id"])
                .execute()
                .data
                or []
            )
            if existing:
                res = (
                    current_user.supabase.table("calendar_events")
                    .update(record)
                    .eq("id", existing[0]["id"])
                    .execute()
                )
            else:
                res = current_user.supabase.table("calendar_events").insert(record).execute()
            if res.data:
                saved.append(CalendarEventOut(**res.data[0]))

        current_user.supabase.table("integrations").update(
            {"last_synced_at": datetime.now(timezone.utc).isoformat()}
        ).eq("id", acct_id).execute()

    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="calendar_event",
        action="calendar.synced",
        details={"synced_count": len(saved)},
    )
    return saved


@router.post("/schedule/events/propose")
def propose_calendar_event_for_approval(
    body: CalendarEventProposeRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, str]:
    """Queue a calendar create/cancel change in Approvals. Never modifies Google Calendar directly."""
    payload = body.model_dump(mode="json", exclude_none=True)
    payload_hash = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    action_label = "Create" if body.action == "create" else "Cancel"
    rows = (
        current_user.supabase.table("approvals")
        .insert(
            {
                "user_id": current_user.id,
                "action_type": "calendar_event",
                "title": f"{action_label} calendar event: {body.title}",
                "description": f"{action_label} event on Google Calendar ({body.start_at or body.external_id or ''})",
                "payload": payload,
                "payload_hash": payload_hash,
                "requested_by": "user",
            }
        )
        .execute()
        .data
        or []
    )
    if not rows:
        raise HTTPException(status_code=500, detail="Failed to queue calendar approval.")
    apr_id = rows[0]["id"]
    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="approval",
        entity_id=apr_id,
        action="approval.requested",
        details={"action_type": "calendar_event", "title": body.title},
    )
    return {"approval_id": apr_id, "status": "pending"}


@router.post("/commitments", response_model=CommitmentOut, status_code=status.HTTP_201_CREATED)
def create_commitment(
    body: CommitmentCreate,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> CommitmentOut:
    payload = body.model_dump(mode="json", exclude_none=True)
    payload["user_id"] = current_user.id
    res = current_user.supabase.table("commitments").insert(payload).execute()
    rows = res.data or []
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create commitment.",
        )
    created = CommitmentOut(**rows[0])
    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="commitment",
        entity_id=created.id,
        action="commitment.created",
        details={"title": created.title, "direction": created.direction},
    )
    return created

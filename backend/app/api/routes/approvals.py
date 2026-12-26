from datetime import datetime, timezone
import hashlib
import json
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.audit import record_activity
from app.core.auth import AuthenticatedUser, get_current_user
from app.core.config import Settings, get_settings
from app.integrations.google_api import (
    cancel_calendar_event,
    create_calendar_event,
    get_valid_google_access_token,
    send_gmail_message,
)
from app.integrations.google_drive import create_drive_text_file
from app.api.routes.expanded_integrations import send_whatsapp_message
from app.schemas.approvals import (
    ApprovalCreate,
    ApprovalDecision,
    ApprovalEditRequest,
    ApprovalOut,
    ApprovalStatus,
)

router = APIRouter(prefix="/api/v1", tags=["approvals"])


def _hash_payload(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@router.get("/approvals", response_model=list[ApprovalOut])
def list_approvals(
    approval_status: ApprovalStatus | None = Query(default=None, alias="status"),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> list[ApprovalOut]:
    query = current_user.supabase.table("approvals").select("*").order("created_at", desc=True)
    if approval_status is not None:
        query = query.eq("status", approval_status)
    res = query.execute()
    return [ApprovalOut(**row) for row in (res.data or [])]


@router.post("/approvals", response_model=ApprovalOut, status_code=status.HTTP_201_CREATED)
def create_approval(
    body: ApprovalCreate,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> ApprovalOut:
    payload = body.model_dump(mode="json", exclude_none=True)
    payload["user_id"] = current_user.id
    payload["payload_hash"] = _hash_payload(body.payload)
    res = current_user.supabase.table("approvals").insert(payload).execute()
    rows = res.data or []
    if not rows:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to create approval.")
    created = ApprovalOut(**rows[0])
    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="approval",
        entity_id=created.id,
        action="approval.requested",
        actor=created.requested_by if created.requested_by in ("user", "smiley", "system") else "smiley",
        details={"action_type": created.action_type, "title": created.title, "payload_hash": created.payload_hash},
    )
    return created


@router.patch("/approvals/{approval_id}", response_model=ApprovalOut)
def edit_pending_approval(
    approval_id: str,
    body: ApprovalEditRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> ApprovalOut:
    """Edit a pending approval's title, description, or payload and recompute payload_hash."""
    existing_res = (
        current_user.supabase.table("approvals")
        .select("*")
        .eq("id", approval_id)
        .execute()
    )
    rows = existing_res.data or []
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found.")
    if rows[0].get("status") != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only pending approvals can be edited.",
        )

    updates: dict = {}
    if body.title is not None:
        updates["title"] = body.title.strip()
    if body.description is not None:
        updates["description"] = body.description
    if body.payload is not None:
        updates["payload"] = body.payload
        updates["payload_hash"] = _hash_payload(body.payload)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields provided to edit.")

    res = (
        current_user.supabase.table("approvals")
        .update(updates)
        .eq("id", approval_id)
        .execute()
    )
    updated = ApprovalOut(**(res.data or [rows[0]])[0])
    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="approval",
        entity_id=updated.id,
        action="approval.edited",
        details={"title": updated.title, "payload_hash": updated.payload_hash},
    )
    return updated


@router.post("/approvals/{approval_id}/decide", response_model=ApprovalOut)
def decide_approval(
    approval_id: str,
    body: ApprovalDecision,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> ApprovalOut:
    existing_res = (
        current_user.supabase.table("approvals")
        .select("*")
        .eq("id", approval_id)
        .execute()
    )
    existing_rows = existing_res.data or []
    if not existing_rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found.")
    if existing_rows[0].get("status") != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Approval request has already been decided.",
        )

    updates: dict = {
        "status": body.decision,
        "decided_at": datetime.now(timezone.utc).isoformat(),
    }
    if body.decision_note is not None:
        updates["decision_note"] = body.decision_note

    res = (
        current_user.supabase.table("approvals")
        .update(updates)
        .eq("id", approval_id)
        .execute()
    )
    rows = res.data or []
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found.")
    updated = ApprovalOut(**rows[0])
    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="approval",
        entity_id=updated.id,
        action=f"approval.{body.decision}",
        details={"title": updated.title, "payload_hash": updated.payload_hash, "note": body.decision_note},
    )
    return updated


@router.post("/approvals/{approval_id}/execute", response_model=ApprovalOut)
async def execute_approved_action(
    approval_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> ApprovalOut:
    """Execute an explicitly approved action after verifying payload hash integrity."""
    existing_res = (
        current_user.supabase.table("approvals")
        .select("*")
        .eq("id", approval_id)
        .execute()
    )
    rows = existing_res.data or []
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found.")
    row = rows[0]

    if row.get("status") != "approved":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot execute approval with status '{row.get('status')}'. Must be 'approved'.",
        )

    if row.get("expires_at"):
        try:
            exp_dt = datetime.fromisoformat(str(row["expires_at"]).replace("Z", "+00:00"))
            if exp_dt.tzinfo is None:
                exp_dt = exp_dt.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) > exp_dt:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Approval has expired and must be re-authorized.",
                )
        except ValueError:
            pass

    payload = row.get("payload") or {}
    expected_hash = row.get("payload_hash")
    if expected_hash and _hash_payload(payload) != expected_hash:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Approval payload integrity check failed.",
        )

    action_type = row.get("action_type")
    if action_type == "send_email":
        try:
            access_token = await get_valid_google_access_token(
                current_user.supabase,
                settings,
                integration_id=payload.get("integration_id"),
            )
            await send_gmail_message(
                access_token=access_token,
                to_email=str(payload["to_email"]),
                subject=str(payload["subject"]),
                body=str(payload["body"]),
                thread_id=payload.get("thread_id"),
            )
        except RuntimeError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        except Exception as exc:
            current_user.supabase.table("approvals").update({"status": "failed"}).eq(
                "id", approval_id
            ).execute()
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to send email via Gmail API.",
            ) from exc
    elif action_type == "calendar_event":
        try:
            access_token = await get_valid_google_access_token(
                current_user.supabase,
                settings,
                integration_id=payload.get("integration_id"),
            )
            if payload.get("action") == "cancel" and payload.get("external_id"):
                await cancel_calendar_event(
                    access_token=access_token, external_id=str(payload["external_id"])
                )
            else:
                await create_calendar_event(
                    access_token=access_token,
                    title=str(payload["title"]),
                    start_at=str(payload["start_at"]),
                    end_at=str(payload["end_at"]),
                    description=payload.get("description"),
                    location=payload.get("location"),
                )
        except RuntimeError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        except Exception as exc:
            current_user.supabase.table("approvals").update({"status": "failed"}).eq(
                "id", approval_id
            ).execute()
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to update Google Calendar event.",
            ) from exc
    elif action_type == "create_drive_doc":
        try:
            access_token = await get_valid_google_access_token(
                current_user.supabase,
                settings,
                integration_id=payload.get("integration_id"),
            )
            await create_drive_text_file(
                access_token=access_token,
                title=str(payload["title"]),
                content=str(payload["content"]),
            )
        except RuntimeError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        except Exception as exc:
            current_user.supabase.table("approvals").update({"status": "failed"}).eq(
                "id", approval_id
            ).execute()
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to create Google Drive document.",
            ) from exc
    elif action_type == "send_whatsapp":
        if not settings.whatsapp_access_token.strip() or not settings.whatsapp_phone_number_id.strip():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="WhatsApp Business Cloud API is not configured.",
            )
        try:
            await send_whatsapp_message(
                access_token=settings.whatsapp_access_token.strip(),
                phone_number_id=settings.whatsapp_phone_number_id.strip(),
                to_phone=str(payload["to_phone"]),
                body=str(payload["body"]),
            )
        except Exception as exc:
            current_user.supabase.table("approvals").update({"status": "failed"}).eq(
                "id", approval_id
            ).execute()
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to send WhatsApp message.",
            ) from exc
    elif action_type == "create_drive_doc":
        try:
            access_token = await get_valid_google_access_token(
                current_user.supabase,
                settings,
                integration_id=payload.get("integration_id"),
            )
            await create_drive_text_file(
                access_token=access_token,
                title=str(payload["title"]),
                content=str(payload["content"]),
            )
        except RuntimeError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        except Exception as exc:
            current_user.supabase.table("approvals").update({"status": "failed"}).eq(
                "id", approval_id
            ).execute()
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to create Google Drive document.",
            ) from exc
    elif action_type == "desktop_action":
        agents = (
            current_user.supabase.table("desktop_agents")
            .select("id")
            .order("created_at", desc=True)
            .limit(1)
            .execute()
            .data
            or []
        )
        if not agents:
            raise HTTPException(status_code=400, detail="No paired Windows Desktop Agent found.")
        tool_name = str(payload.get("tool_name") or "").replace("desktop:", "")
        cmd_args = payload.get("arguments") or {}
        if isinstance(cmd_args.get("arguments"), dict):
            cmd_args = cmd_args["arguments"]
        current_user.supabase.table("desktop_commands").insert(
            {
                "user_id": current_user.id,
                "agent_id": agents[0]["id"],
                "task_id": row.get("task_id"),
                "step_id": row.get("step_id"),
                "tool_name": tool_name,
                "arguments": cmd_args,
                "status": "pending",
            }
        ).execute()
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Execution for action_type '{action_type}' is not supported.",
        )

    executed_at = datetime.now(timezone.utc).isoformat()
    upd_res = (
        current_user.supabase.table("approvals")
        .update({"status": "executed", "executed_at": executed_at})
        .eq("id", approval_id)
        .execute()
    )
    updated = ApprovalOut(**(upd_res.data or [row])[0])
    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="approval",
        entity_id=updated.id,
        action="approval.executed",
        details={"action_type": updated.action_type, "to_email": payload.get("to_email")},
    )
    if row.get("step_id") and row.get("task_id"):
        from app.ai.orchestrator import advance_operator_task

        step_state = "waiting_local" if action_type == "desktop_action" else "completed"
        current_user.supabase.table("operator_steps").update(
            {"status": step_state, "verified": step_state == "completed", "completed_at": executed_at if step_state == "completed" else None}
        ).eq("id", row["step_id"]).execute()
        await advance_operator_task(
            supabase=current_user.supabase,
            user_id=current_user.id,
            task_id=row["task_id"],
        )
    return updated

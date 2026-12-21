from datetime import datetime, timezone
import hashlib
import json
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.ai.base import AIMessage
from app.ai.brain import _extract_json_object, _persist_usage
from app.ai.factory import get_ai_provider
from app.ai.memory import sanitize_for_external_provider
from app.core.audit import record_activity
from app.core.auth import AuthenticatedUser, get_current_user
from app.core.config import Settings, get_settings
from app.integrations.google_api import (
    GoogleAPIError,
    GoogleAuthError,
    fetch_gmail_sync,
    get_valid_google_access_token,
)
from app.schemas.comms_schedule import (
    DraftReplyOut,
    DraftReplyRequest,
    MessageCategory,
    MessageOut,
    SyncMessagesOut,
)

router = APIRouter(prefix="/api/v1/communications", tags=["communications"])


def _heuristic_classify(subject: str, snippet: str) -> tuple[MessageCategory, bool, str]:
    text = f"{subject} {snippet}".lower()
    if any(k in text for k in ("urgent", "asap", "deadline", "overdue", "action required")):
        return "urgent", True, snippet[:160]
    if any(k in text for k in ("?", "please reply", "let me know", "confirm", "follow up")):
        return "needs_reply", True, snippet[:160]
    if any(k in text for k in ("unsubscribe", "newsletter", "digest")):
        return "newsletter", False, snippet[:160]
    return "fyi", False, snippet[:160]


@router.get("/messages", response_model=list[MessageOut])
def list_messages(
    category: MessageCategory | None = Query(default=None),
    box: Literal["all", "inbox", "unread", "important", "sent"] = Query(default="all"),
    integration_id: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=120),
    thread_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=150),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> list[MessageOut]:
    query = (
        current_user.supabase.table("messages")
        .select("*")
        .order("received_at", desc=True)
        .limit(limit)
    )
    if integration_id:
        query = query.eq("integration_id", integration_id)
    if category is not None:
        query = query.eq("category", category)
    if box == "unread":
        query = query.eq("is_unread", True)
    elif box == "important":
        query = query.eq("is_important", True)
    elif box == "sent":
        query = query.eq("is_sent", True)
    elif box == "inbox":
        query = query.eq("is_sent", False)
    if thread_id:
        query = query.eq("thread_id", thread_id)

    rows = query.execute().data or []
    if q and q.strip():
        needle = q.strip().lower()
        rows = [
            r
            for r in rows
            if needle in str(r.get("subject", "")).lower()
            or needle in str(r.get("sender_name", "")).lower()
            or needle in str(r.get("sender_email", "")).lower()
            or needle in str(r.get("snippet", "")).lower()
            or needle in str(r.get("body_text", "")).lower()
        ]
    return [MessageOut(**row) for row in rows]


@router.get("/threads/{thread_id}", response_model=list[MessageOut])
def get_thread_messages(
    thread_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> list[MessageOut]:
    rows = (
        current_user.supabase.table("messages")
        .select("*")
        .eq("thread_id", thread_id)
        .order("received_at")
        .execute()
        .data
        or []
    )
    return [MessageOut(**row) for row in rows]


@router.post("/sync", response_model=SyncMessagesOut)
async def sync_gmail_messages(
    full_sync: bool = Query(default=False),
    integration_id: str | None = Query(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> SyncMessagesOut:
    integ_query = (
        current_user.supabase.table("integrations")
        .select("id,account_email,gmail_history_id,status")
        .eq("provider", "google")
    )
    if integration_id:
        integ_query = integ_query.eq("id", integration_id)
    integ_rows = [r for r in (integ_query.execute().data or []) if r.get("status") == "connected"]
    if not integ_rows:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No connected Google account found. Connect one in Settings.",
        )

    total_synced = 0
    used_ai_any = False
    last_mode = "full"
    last_history_id: str | None = None

    for integ in integ_rows:
        acct_id = str(integ["id"])
        acct_email = integ.get("account_email")
        prev_history_id = None if full_sync else integ.get("gmail_history_id")

        def _record_sync_error(message: str, target_id: str = acct_id) -> None:
            current_user.supabase.table("integrations").update({"sync_error": message}).eq(
                "id", target_id
            ).execute()

        try:
            access_token = await get_valid_google_access_token(
                current_user.supabase, settings, integration_id=acct_id
            )
            try:
                raw_messages, new_history_id, sync_mode = await fetch_gmail_sync(
                    access_token, history_id=prev_history_id, max_messages=30
                )
            except GoogleAPIError as api_err:
                if api_err.status_code == 401:
                    access_token = await get_valid_google_access_token(
                        current_user.supabase, settings, integration_id=acct_id, force_refresh=True
                    )
                    raw_messages, new_history_id, sync_mode = await fetch_gmail_sync(
                        access_token, history_id=prev_history_id, max_messages=30
                    )
                else:
                    raise
        except GoogleAuthError as exc:
            _record_sync_error(str(exc))
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
        except GoogleAPIError as exc:
            msg = f"Gmail API error ({exc.status_code}): {exc}"
            _record_sync_error(msg)
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=msg) from exc
        except RuntimeError as exc:
            _record_sync_error(str(exc))
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        except Exception as exc:
            msg = f"Unexpected Gmail sync error: {type(exc).__name__}"
            _record_sync_error(msg)
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=msg) from exc

        provider = get_ai_provider(settings)
        used_ai = False
        ai_map: dict[str, dict] = {}

        if provider.is_configured() and raw_messages:
            try:
                sanitized_items = [
                    {
                        "external_id": m["external_id"],
                        "subject": sanitize_for_external_provider(m["subject"]),
                        "snippet": sanitize_for_external_provider(m["snippet"]),
                    }
                    for m in raw_messages[:20]
                ]
                resp = await provider.generate(
                    [
                        AIMessage(
                            role="system",
                            content=(
                                "Classify each email into category "
                                '("urgent"|"needs_reply"|"fyi"|"newsletter"|"other"), '
                                "needs_reply (bool), and summary (1 short sentence). "
                                'Return ONLY JSON: {"items": [{"external_id": "...", "category": "...", "needs_reply": true, "summary": "..."}]}'
                            ),
                        ),
                        AIMessage(role="user", content=json.dumps(sanitized_items)),
                    ],
                    temperature=0.1,
                )
                _persist_usage(current_user.supabase, current_user.id, "gmail_classify", resp.usage)
                parsed = _extract_json_object(resp.content)
                for item in parsed.get("items") or []:
                    ai_map[str(item.get("external_id"))] = item
                used_ai = True
                used_ai_any = True
            except Exception:
                used_ai = False

        for msg in raw_messages:
            ai_info = ai_map.get(msg["external_id"])
            if ai_info:
                cat = ai_info.get("category", "other")
                if cat not in ("urgent", "needs_reply", "fyi", "newsletter", "other"):
                    cat = "other"
                needs_reply = bool(ai_info.get("needs_reply", False))
                summary = str(ai_info.get("summary") or msg["snippet"][:160])
            else:
                cat, needs_reply, summary = _heuristic_classify(msg["subject"], msg["snippet"])

            record = {
                "user_id": current_user.id,
                "integration_id": acct_id,
                "account_email": acct_email,
                "provider": "gmail",
                "external_id": msg["external_id"],
                "thread_id": msg["thread_id"],
                "sender_name": msg["sender_name"],
                "sender_email": msg["sender_email"],
                "recipients": msg.get("recipients") or [],
                "subject": msg["subject"],
                "snippet": msg["snippet"],
                "body_text": msg.get("body_text") or "",
                "labels": msg.get("labels") or [],
                "is_unread": bool(msg.get("is_unread", False)),
                "is_important": bool(msg.get("is_important", False)),
                "is_sent": bool(msg.get("is_sent", False)),
                "ai_summary": summary,
                "category": cat,
                "needs_reply": needs_reply,
                "received_at": msg["received_at"],
            }
            existing = (
                current_user.supabase.table("messages")
                .select("id")
                .eq("provider", "gmail")
                .eq("external_id", msg["external_id"])
                .execute()
                .data
                or []
            )
            if existing:
                current_user.supabase.table("messages").update(record).eq(
                    "id", existing[0]["id"]
                ).execute()
            else:
                current_user.supabase.table("messages").insert(record).execute()
            total_synced += 1

        update_integ: dict = {
            "last_synced_at": datetime.now(timezone.utc).isoformat(),
            "sync_error": None,
        }
        if new_history_id:
            update_integ["gmail_history_id"] = new_history_id
        current_user.supabase.table("integrations").update(update_integ).eq("id", acct_id).execute()
        last_mode = sync_mode
        last_history_id = new_history_id

    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="message",
        action="gmail.synced",
        details={"synced_count": total_synced, "sync_mode": last_mode, "ai_classified": used_ai_any},
    )
    return SyncMessagesOut(
        synced_count=total_synced,
        categorized_with_ai=used_ai_any,
        sync_mode=last_mode,
        history_id=last_history_id,
    )


@router.post("/messages/{message_id}/draft-reply", response_model=DraftReplyOut)
async def draft_reply_for_approval(
    message_id: str,
    body: DraftReplyRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> DraftReplyOut:
    """Draft a contextual reply and queue it in approvals. Never sends automatically."""
    msg_rows = (
        current_user.supabase.table("messages").select("*").eq("id", message_id).execute().data
        or []
    )
    if not msg_rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found.")
    msg = msg_rows[0]
    to_email = msg.get("sender_email")
    if not to_email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Sender email address is missing on this message.",
        )

    subject = msg.get("subject") or "Re: Follow-up"
    if not subject.lower().startswith("re:"):
        subject = f"Re: {subject}"

    provider = get_ai_provider(settings)
    draft_body = (
        f"Hi {msg.get('sender_name') or 'there'},\n\n"
        f"Thank you for your message regarding \"{msg.get('subject')}\". "
        f"{body.instructions or 'I will follow up with details shortly.'}\n\nBest regards"
    )

    if provider.is_configured():
        try:
            resp = await provider.generate(
                [
                    AIMessage(
                        role="system",
                        content=(
                            "Draft a concise, polite email reply body only (no subject line). "
                            "Do not invent facts."
                        ),
                    ),
                    AIMessage(
                        role="user",
                        content=(
                            f"Original subject: {sanitize_for_external_provider(subject)}\n"
                            f"Content: {sanitize_for_external_provider((msg.get('body_text') or msg.get('snippet') or '')[:1500])}\n"
                            f"User guidance: {sanitize_for_external_provider(body.instructions or 'Acknowledge and respond clearly.')}"
                        ),
                    ),
                ],
                temperature=0.3,
            )
            _persist_usage(current_user.supabase, current_user.id, "draft_reply", resp.usage)
            if resp.content.strip():
                draft_body = resp.content.strip()
        except Exception:
            pass

    payload = {
        "to_email": to_email,
        "subject": subject,
        "body": draft_body,
        "thread_id": msg.get("thread_id"),
        "message_id": message_id,
        "integration_id": msg.get("integration_id"),
        "account_email": msg.get("account_email"),
    }
    payload_hash = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    apr_rows = (
        current_user.supabase.table("approvals")
        .insert(
            {
                "user_id": current_user.id,
                "action_type": "send_email",
                "title": f"Send reply to {msg.get('sender_name') or to_email}",
                "description": f"Subject: {subject}",
                "payload": payload,
                "payload_hash": payload_hash,
                "requested_by": "smiley",
            }
        )
        .execute()
        .data
        or []
    )
    if not apr_rows:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to queue approval.",
        )

    approval_id = apr_rows[0]["id"]
    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="approval",
        entity_id=approval_id,
        action="approval.requested",
        actor="smiley",
        details={"action_type": "send_email", "to_email": to_email, "subject": subject},
    )

    return DraftReplyOut(
        approval_id=approval_id,
        to_email=to_email,
        subject=subject,
        body=draft_body,
        status="pending",
    )

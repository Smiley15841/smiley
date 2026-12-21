"""Google Gmail & Calendar REST API helpers (server-side, httpx-based)."""

import asyncio
import base64
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import getaddresses, parseaddr, parsedate_to_datetime
import html
import re
from typing import Any
import httpx
from supabase import Client

from app.core.config import Settings
from app.integrations.google_oauth import compute_expiry_iso, refresh_google_access_token

GMAIL_BASE = "https://gmail.googleapis.com/gmail/v1/users/me"
CALENDAR_BASE = "https://www.googleapis.com/calendar/v3/calendars/primary"
_HTML_TAG_RE = re.compile(r"<[^>]+>")


class GoogleAuthError(RuntimeError):
    """Raised when Google OAuth tokens are missing, expired, or revoked."""


class GoogleAPIError(RuntimeError):
    """Raised when Google REST API returns an error with actionable details."""

    def __init__(self, status_code: int, message: str) -> None:
        self.status_code = status_code
        super().__init__(message)


def _extract_google_error(resp: httpx.Response) -> str:
    try:
        data = resp.json()
        if isinstance(data, dict):
            if isinstance(data.get("error"), dict) and data["error"].get("message"):
                return str(data["error"]["message"])
            if data.get("error_description"):
                return str(data["error_description"])
            if data.get("error"):
                return str(data["error"])
    except Exception:
        pass
    return f"HTTP {resp.status_code}"


def _decode_b64url(data: str) -> str:
    padded = data + "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8", errors="replace")


def extract_body_text(payload: dict[str, Any]) -> str:
    """Extract readable plain text from a Gmail message payload."""
    mime = payload.get("mimeType", "")
    body_data = (payload.get("body") or {}).get("data")
    if mime == "text/plain" and body_data:
        return _decode_b64url(body_data).strip()

    parts = payload.get("parts") or []
    plain_chunks: list[str] = []
    html_chunks: list[str] = []
    for part in parts:
        sub_mime = part.get("mimeType", "")
        if sub_mime == "text/plain" and (part.get("body") or {}).get("data"):
            plain_chunks.append(_decode_b64url(part["body"]["data"]).strip())
        elif sub_mime == "text/html" and (part.get("body") or {}).get("data"):
            raw_html = _decode_b64url(part["body"]["data"])
            html_chunks.append(html.unescape(_HTML_TAG_RE.sub(" ", raw_html)).strip())
        elif part.get("parts"):
            nested = extract_body_text(part)
            if nested:
                plain_chunks.append(nested)

    if plain_chunks:
        return "\n".join(plain_chunks)[:8000]
    if html_chunks:
        return re.sub(r"\s+", " ", "\n".join(html_chunks)).strip()[:8000]
    if mime == "text/html" and body_data:
        raw_html = _decode_b64url(body_data)
        return re.sub(r"\s+", " ", html.unescape(_HTML_TAG_RE.sub(" ", raw_html))).strip()[:8000]
    return ""


def _parse_gmail_message(data: dict[str, Any]) -> dict[str, Any]:
    payload = data.get("payload") or {}
    hdrs = {
        h["name"].lower(): h["value"]
        for h in (payload.get("headers") or [])
    }
    sender_name, sender_email = parseaddr(hdrs.get("from", ""))
    recipients = [
        addr
        for _name, addr in getaddresses([hdrs.get("to", ""), hdrs.get("cc", "")])
        if addr
    ]
    received_iso = None
    if hdrs.get("date"):
        try:
            dt = parsedate_to_datetime(hdrs["date"])
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            received_iso = dt.astimezone(timezone.utc).isoformat()
        except Exception:
            received_iso = None

    labels = [str(lbl) for lbl in (data.get("labelIds") or [])]
    body_text = extract_body_text(payload) or (data.get("snippet") or "")

    return {
        "external_id": data["id"],
        "thread_id": data.get("threadId"),
        "sender_name": sender_name or sender_email or "Unknown",
        "sender_email": sender_email or None,
        "recipients": recipients,
        "subject": hdrs.get("subject") or "(No subject)",
        "snippet": data.get("snippet") or "",
        "body_text": body_text,
        "labels": labels,
        "is_unread": "UNREAD" in labels,
        "is_important": "IMPORTANT" in labels or "STARRED" in labels,
        "is_sent": "SENT" in labels,
        "received_at": received_iso or datetime.now(timezone.utc).isoformat(),
    }


async def get_valid_google_access_token(
    supabase: Client,
    settings: Settings,
    *,
    integration_id: str | None = None,
    force_refresh: bool = False,
) -> str:
    """Return a valid Google OAuth access token for a specific (or primary) integration."""
    query = (
        supabase.table("integrations")
        .select("id,access_token,refresh_token,token_expires_at,status")
        .eq("provider", "google")
    )
    if integration_id:
        query = query.eq("id", integration_id)
    res = query.execute()
    rows = [r for r in (res.data or []) if r.get("status") == "connected"]
    if not rows:
        raise GoogleAuthError("Google account is not connected. Connect it in Settings.")

    row = rows[0]
    access_token = row.get("access_token")
    refresh_token = row.get("refresh_token")
    expires_raw = row.get("token_expires_at")

    needs_refresh = force_refresh or not access_token
    if expires_raw and not needs_refresh:
        try:
            exp = datetime.fromisoformat(str(expires_raw).replace("Z", "+00:00"))
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)
            if exp <= datetime.now(timezone.utc) + timedelta(seconds=60):
                needs_refresh = True
        except ValueError:
            needs_refresh = True

    if needs_refresh:
        if not refresh_token:
            raise GoogleAuthError(
                "Google access token expired and no refresh token is stored. Reconnect Google in Settings."
            )
        try:
            refreshed = await refresh_google_access_token(refresh_token, settings)
        except httpx.HTTPStatusError as exc:
            detail = _extract_google_error(exc.response)
            raise GoogleAuthError(
                f"Google token refresh failed ({detail}). Please reconnect Google in Settings."
            ) from exc
        access_token = refreshed["access_token"]
        supabase.table("integrations").update(
            {
                "access_token": access_token,
                "token_expires_at": compute_expiry_iso(refreshed.get("expires_in")),
                "sync_error": None,
            }
        ).eq("id", row["id"]).execute()

    return str(access_token)


async def _fetch_messages_by_ids(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    msg_ids: list[str],
) -> list[dict[str, Any]]:
    sem = asyncio.Semaphore(5)

    async def _one(msg_id: str) -> dict[str, Any] | None:
        async with sem:
            resp = await client.get(
                f"{GMAIL_BASE}/messages/{msg_id}",
                headers=headers,
                params={"format": "full"},
            )
            if resp.status_code == 404:
                return None
            if resp.status_code >= 400:
                raise GoogleAPIError(resp.status_code, _extract_google_error(resp))
            return _parse_gmail_message(resp.json())

    raw = await asyncio.gather(*(_one(mid) for mid in msg_ids))
    return [m for m in raw if m is not None]


async def fetch_gmail_sync(
    access_token: str,
    *,
    history_id: str | None = None,
    max_messages: int = 30,
) -> tuple[list[dict[str, Any]], str | None, str]:
    """
    Sync Gmail using incremental historyId when available, or paginated full sync.
    Returns (messages, new_history_id, sync_mode).
    """
    headers = {"Authorization": f"Bearer {access_token}"}
    async with httpx.AsyncClient(timeout=25.0) as client:
        if history_id:
            changed_ids: list[str] = []
            seen: set[str] = set()
            page_token: str | None = None
            new_history_id: str | None = history_id
            history_valid = True

            while True:
                params: dict[str, Any] = {
                    "startHistoryId": history_id,
                    "historyTypes": ["messageAdded", "labelAdded", "labelRemoved"],
                    "maxResults": 100,
                }
                if page_token:
                    params["pageToken"] = page_token
                h_resp = await client.get(f"{GMAIL_BASE}/history", headers=headers, params=params)
                if h_resp.status_code == 404:
                    history_valid = False
                    break
                if h_resp.status_code >= 400:
                    raise GoogleAPIError(h_resp.status_code, _extract_google_error(h_resp))

                h_data = h_resp.json()
                if h_data.get("historyId"):
                    new_history_id = str(h_data["historyId"])
                for entry in h_data.get("history") or []:
                    for bucket in ("messagesAdded", "labelsAdded", "labelsRemoved"):
                        for item in entry.get(bucket) or []:
                            mid = (item.get("message") or {}).get("id")
                            if mid and mid not in seen:
                                seen.add(mid)
                                changed_ids.append(mid)
                page_token = h_data.get("nextPageToken")
                if not page_token or len(changed_ids) >= max_messages:
                    break

            if history_valid:
                msgs = await _fetch_messages_by_ids(client, headers, changed_ids[:max_messages])
                return msgs, new_history_id, "incremental"

        # Initial / fallback full sync with pagination
        profile_resp = await client.get(f"{GMAIL_BASE}/profile", headers=headers)
        if profile_resp.status_code >= 400:
            raise GoogleAPIError(profile_resp.status_code, _extract_google_error(profile_resp))
        latest_history_id = str(profile_resp.json().get("historyId") or "") or None

        msg_ids: list[str] = []
        seen_ids: set[str] = set()
        page_token = None
        while len(msg_ids) < max_messages:
            params = {
                "maxResults": min(20, max_messages - len(msg_ids)),
                "q": "in:inbox OR in:sent",
            }
            if page_token:
                params["pageToken"] = page_token
            list_resp = await client.get(f"{GMAIL_BASE}/messages", headers=headers, params=params)
            if list_resp.status_code >= 400:
                raise GoogleAPIError(list_resp.status_code, _extract_google_error(list_resp))
            list_data = list_resp.json()
            for item in list_data.get("messages") or []:
                mid = item.get("id")
                if mid and mid not in seen_ids:
                    seen_ids.add(mid)
                    msg_ids.append(mid)
            page_token = list_data.get("nextPageToken")
            if not page_token:
                break

        msgs = await _fetch_messages_by_ids(client, headers, msg_ids)
        return msgs, latest_history_id, "full"


async def fetch_gmail_messages(access_token: str, max_results: int = 12) -> list[dict[str, Any]]:
    """Backward-compatible wrapper returning messages from initial sync."""
    msgs, _hist, _mode = await fetch_gmail_sync(access_token, max_messages=max_results)
    return msgs


async def fetch_gmail_thread(access_token: str, thread_id: str) -> list[dict[str, Any]]:
    """Retrieve all messages in a Gmail thread."""
    headers = {"Authorization": f"Bearer {access_token}"}
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.get(
            f"{GMAIL_BASE}/threads/{thread_id}",
            headers=headers,
            params={"format": "full"},
        )
        if resp.status_code >= 400:
            raise GoogleAPIError(resp.status_code, _extract_google_error(resp))
        return [_parse_gmail_message(m) for m in (resp.json().get("messages") or [])]


async def send_gmail_message(
    *,
    access_token: str,
    to_email: str,
    subject: str,
    body: str,
    thread_id: str | None = None,
) -> dict[str, Any]:
    """Send an email via Gmail API. Must ONLY be called for an approved action."""
    msg = EmailMessage()
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")
    payload: dict[str, Any] = {"raw": raw}
    if thread_id:
        payload["threadId"] = thread_id

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            f"{GMAIL_BASE}/messages/send",
            headers={"Authorization": f"Bearer {access_token}"},
            json=payload,
        )
        if resp.status_code >= 400:
            raise GoogleAPIError(resp.status_code, _extract_google_error(resp))
        return resp.json()


async def fetch_calendar_events(access_token: str, days_ahead: int = 7) -> list[dict[str, Any]]:
    """Fetch upcoming Google Calendar events for the next N days."""
    now = datetime.now(timezone.utc)
    time_min = (now - timedelta(hours=12)).isoformat()
    time_max = (now + timedelta(days=days_ahead)).isoformat()

    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.get(
            f"{CALENDAR_BASE}/events",
            headers={"Authorization": f"Bearer {access_token}"},
            params={
                "timeMin": time_min,
                "timeMax": time_max,
                "singleEvents": "true",
                "orderBy": "startTime",
                "maxResults": 50,
            },
        )
        if resp.status_code >= 400:
            raise GoogleAPIError(resp.status_code, _extract_google_error(resp))
        items = resp.json().get("items") or []

    events: list[dict[str, Any]] = []
    for item in items:
        start_obj = item.get("start") or {}
        end_obj = item.get("end") or {}
        start_val = start_obj.get("dateTime") or (
            f"{start_obj['date']}T00:00:00Z" if start_obj.get("date") else None
        )
        end_val = end_obj.get("dateTime") or (
            f"{end_obj['date']}T23:59:59Z" if end_obj.get("date") else None
        )
        if not start_val or not end_val:
            continue

        attendees = item.get("attendees") or []
        self_attendee = next((a for a in attendees if a.get("self")), None)
        response_status = (self_attendee or {}).get("responseStatus", "accepted")
        if response_status not in ("accepted", "needsAction", "declined", "tentative"):
            response_status = "accepted"

        status_val = item.get("status", "confirmed")
        if status_val not in ("confirmed", "tentative", "cancelled"):
            status_val = "confirmed"

        events.append(
            {
                "external_id": item["id"],
                "title": item.get("summary") or "(Untitled event)",
                "description": item.get("description"),
                "start_at": start_val,
                "end_at": end_val,
                "location": item.get("location"),
                "status": status_val,
                "response_status": response_status,
            }
        )
    return events


async def create_calendar_event(
    *,
    access_token: str,
    title: str,
    start_at: str,
    end_at: str,
    description: str | None = None,
    location: str | None = None,
) -> dict[str, Any]:
    """Create a Google Calendar event. Must ONLY be called for an approved action."""
    body: dict[str, Any] = {
        "summary": title,
        "start": {"dateTime": start_at},
        "end": {"dateTime": end_at},
    }
    if description:
        body["description"] = description
    if location:
        body["location"] = location

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            f"{CALENDAR_BASE}/events",
            headers={"Authorization": f"Bearer {access_token}"},
            json=body,
        )
        if resp.status_code >= 400:
            raise GoogleAPIError(resp.status_code, _extract_google_error(resp))
        return resp.json()


async def cancel_calendar_event(*, access_token: str, external_id: str) -> None:
    """Cancel/delete a Google Calendar event. Must ONLY be called for an approved action."""
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.delete(
            f"{CALENDAR_BASE}/events/{external_id}",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if resp.status_code >= 400 and resp.status_code != 404:
            raise GoogleAPIError(resp.status_code, _extract_google_error(resp))

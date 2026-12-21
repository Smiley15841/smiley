import asyncio
from datetime import datetime, timezone
from typing import Any

import httpx

from app.core.auth import AuthenticatedUser, get_current_user
from app.core.config import Settings, get_settings
from app.main import app


class _FakeResponse:
    def __init__(self, data: list[dict[str, Any]]) -> None:
        self.data = data


class _FakeQuery:
    def __init__(self, store: dict[str, list[dict[str, Any]]], table: str, user_id: str) -> None:
        self._store = store
        self._table = table
        self._user_id = user_id
        self._op = "select"
        self._payload: dict[str, Any] = {}
        self._filters: list[tuple[str, Any]] = []
        self._limit: int | None = None

    def select(self, *_args: Any) -> "_FakeQuery":
        self._op = "select"
        return self

    def insert(self, payload: dict[str, Any]) -> "_FakeQuery":
        self._op = "insert"
        self._payload = dict(payload)
        return self

    def update(self, payload: dict[str, Any]) -> "_FakeQuery":
        self._op = "update"
        self._payload = dict(payload)
        return self

    def eq(self, col: str, val: Any) -> "_FakeQuery":
        self._filters.append((col, val))
        return self

    def order(self, *_args: Any, **_kwargs: Any) -> "_FakeQuery":
        return self

    def limit(self, n: int) -> "_FakeQuery":
        self._limit = n
        return self

    def execute(self) -> _FakeResponse:
        rows = self._store.setdefault(self._table, [])
        now = datetime.now(timezone.utc).isoformat()
        if self._op == "insert":
            row = {
                "id": f"{self._table}-{len(rows)+1}",
                "created_at": now,
                "updated_at": now,
                "status": "pending" if self._table == "approvals" else self._payload.get("status", "open"),
                **self._payload,
            }
            rows.append(row)
            return _FakeResponse([row])
        matched = [
            r
            for r in rows
            if r.get("user_id") == self._user_id
            and all(r.get(col) == val for col, val in self._filters)
        ]
        if self._op == "select":
            return _FakeResponse(matched[: self._limit] if self._limit else matched)
        if self._op == "update":
            for r in matched:
                r.update(self._payload)
                r["updated_at"] = now
            return _FakeResponse(matched)
        return _FakeResponse([])


class _FakeSupabase:
    def __init__(self, user_id: str = "user-1") -> None:
        self.store: dict[str, list[dict[str, Any]]] = {}
        self.user_id = user_id

    def table(self, name: str) -> _FakeQuery:
        return _FakeQuery(self.store, name, self.user_id)


def _request(method: str, path: str, json_body: dict[str, Any] | None = None) -> httpx.Response:
    async def _do() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.request(method, path, json=json_body)

    return asyncio.run(asyncio.wait_for(_do(), timeout=5.0))


def test_gmail_sync_draft_reply_and_approval_gated_execution(monkeypatch: Any) -> None:
    db = _FakeSupabase()
    sent_calls: list[dict[str, Any]] = []

    async def _fake_token(_sb: Any, _s: Any, **_kwargs: Any) -> str:
        return "google-access-tok"

    async def _fake_gmail(
        _tok: str, *, history_id: str | None = None, max_messages: int = 30
    ) -> tuple[list[dict[str, Any]], str | None, str]:
        mode = "incremental" if history_id else "full"
        return (
            [
                {
                    "external_id": "msg-1",
                    "thread_id": "thr-1",
                    "sender_name": "Prof. Lee",
                    "sender_email": "lee@university.edu",
                    "recipients": ["student@gmail.com"],
                    "subject": "Urgent: Thesis deadline",
                    "snippet": "Please confirm your submission date ASAP.",
                    "body_text": "Please confirm your submission date ASAP.",
                    "labels": ["INBOX", "UNREAD", "IMPORTANT"],
                    "is_unread": True,
                    "is_important": True,
                    "is_sent": False,
                    "received_at": "2026-12-07T08:00:00+00:00",
                }
            ],
            "hist-100",
            mode,
        )

    async def _fake_send(**kwargs: Any) -> dict[str, Any]:
        sent_calls.append(kwargs)
        return {"id": "sent-1"}

    monkeypatch.setattr("app.api.routes.communications.get_valid_google_access_token", _fake_token)
    monkeypatch.setattr("app.api.routes.communications.fetch_gmail_sync", _fake_gmail)
    monkeypatch.setattr("app.api.routes.approvals.get_valid_google_access_token", _fake_token)
    monkeypatch.setattr("app.api.routes.approvals.send_gmail_message", _fake_send)

    db.store["integrations"] = [
        {"id": "integ-1", "user_id": "user-1", "provider": "google", "status": "connected"}
    ]
    fake_user = AuthenticatedUser(id="user-1", email="u@example.com", access_token="tok", supabase=db)  # type: ignore[arg-type]
    app.dependency_overrides[get_current_user] = lambda: fake_user
    app.dependency_overrides[get_settings] = lambda: Settings(ai_provider="none")
    try:
        sync = _request("POST", "/api/v1/communications/sync")
        assert sync.status_code == 200
        assert sync.json()["synced_count"] == 1
        assert sync.json()["sync_mode"] == "full"
        assert sync.json()["history_id"] == "hist-100"

        # Second sync uses stored historyId (incremental)
        sync2 = _request("POST", "/api/v1/communications/sync")
        assert sync2.status_code == 200
        assert sync2.json()["sync_mode"] == "incremental"

        msgs = _request("GET", "/api/v1/communications/messages?box=unread&q=Thesis").json()
        assert len(msgs) == 1
        assert msgs[0]["category"] == "urgent"
        msg_id = msgs[0]["id"]

        thread = _request("GET", "/api/v1/communications/threads/thr-1").json()
        assert len(thread) == 1

        # Drafting a reply queues a pending approval and does NOT send email
        draft = _request("POST", f"/api/v1/communications/messages/{msg_id}/draft-reply", {})
        assert draft.status_code == 200
        apr_id = draft.json()["approval_id"]
        assert draft.json()["status"] == "pending"
        assert len(sent_calls) == 0

        # Executing before approval must fail with 409 Conflict
        pre_exec = _request("POST", f"/api/v1/approvals/{apr_id}/execute")
        assert pre_exec.status_code == 409
        assert len(sent_calls) == 0

        # Approve, then execute -> sends exactly once
        assert _request("POST", f"/api/v1/approvals/{apr_id}/decide", {"decision": "approved"}).status_code == 200
        exec_res = _request("POST", f"/api/v1/approvals/{apr_id}/execute")
        assert exec_res.status_code == 200
        assert exec_res.json()["status"] == "executed"
        assert len(sent_calls) == 1
    finally:
        app.dependency_overrides.clear()


def test_calendar_sync_and_conflict_detection(monkeypatch: Any) -> None:
    db = _FakeSupabase()
    db.store["integrations"] = [
        {"id": "integ-1", "user_id": "user-1", "provider": "google", "status": "connected"}
    ]

    async def _fake_token(_sb: Any, _s: Any, **_kwargs: Any) -> str:
        return "google-access-tok"

    async def _fake_events(_tok: str, days_ahead: int = 7) -> list[dict[str, Any]]:
        return [
            {
                "external_id": "ev-1",
                "title": "Advisor Meeting",
                "description": None,
                "start_at": "2026-12-07T13:00:00+00:00",
                "end_at": "2026-12-07T14:00:00+00:00",
                "location": "Room 201",
                "status": "confirmed",
                "response_status": "accepted",
            },
            {
                "external_id": "ev-2",
                "title": "Lab Seminar",
                "description": None,
                "start_at": "2026-12-07T13:30:00+00:00",
                "end_at": "2026-12-07T14:30:00+00:00",
                "location": None,
                "status": "confirmed",
                "response_status": "needsAction",
            },
        ]

    monkeypatch.setattr("app.api.routes.schedule.get_valid_google_access_token", _fake_token)
    monkeypatch.setattr("app.api.routes.schedule.fetch_calendar_events", _fake_events)

    fake_user = AuthenticatedUser(id="user-1", email="u@example.com", access_token="tok", supabase=db)  # type: ignore[arg-type]
    app.dependency_overrides[get_current_user] = lambda: fake_user
    try:
        assert _request("POST", "/api/v1/schedule/sync").status_code == 200
        overview = _request("GET", "/api/v1/schedule")
        assert overview.status_code == 200
        data = overview.json()
        assert len(data["events"]) == 2
        assert len(data["conflicts"]) == 1
        assert data["conflicts"][0]["event_a_title"] == "Advisor Meeting"
        assert data["conflicts"][0]["event_b_title"] == "Lab Seminar"
    finally:
        app.dependency_overrides.clear()

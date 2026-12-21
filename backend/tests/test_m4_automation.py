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
                "is_read": False,
                "severity": "info",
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


def test_scan_detects_overdue_and_deduplicates_plus_reminders() -> None:
    db = _FakeSupabase()
    db.store["tasks"] = [
        {
            "id": "task-1",
            "user_id": "user-1",
            "title": "Overdue deliverable",
            "status": "todo",
            "due_at": "2020-01-01T10:00:00+00:00",
        }
    ]
    db.store["commitments"] = [
        {
            "id": "com-1",
            "user_id": "user-1",
            "title": "Follow up with advisor",
            "direction": "owed_to_me",
            "status": "open",
        }
    ]
    db.store["messages"] = [
        {
            "id": "msg-1",
            "user_id": "user-1",
            "subject": "Question on lab",
            "sender_name": "Prof",
            "needs_reply": True,
        }
    ]

    fake_user = AuthenticatedUser(id="user-1", email="u@example.com", access_token="tok", supabase=db)  # type: ignore[arg-type]
    app.dependency_overrides[get_current_user] = lambda: fake_user
    try:
        scan1 = _request("POST", "/api/v1/automation/scan")
        assert scan1.status_code == 200
        assert scan1.json()["created_count"] == 3
        assert scan1.json()["overdue_tasks_found"] == 1
        assert scan1.json()["follow_ups_found"] == 2

        # Second scan must not duplicate unread notifications
        scan2 = _request("POST", "/api/v1/automation/scan")
        assert scan2.status_code == 200
        assert scan2.json()["created_count"] == 0

        # Create manual reminder and mark read
        rem = _request("POST", "/api/v1/automation/reminders", {"title": "Submit form", "severity": "warning"})
        assert rem.status_code == 201
        rem_id = rem.json()["id"]
        read_res = _request("PATCH", f"/api/v1/automation/notifications/{rem_id}/read")
        assert read_res.status_code == 200
        assert read_res.json()["is_read"] is True
    finally:
        app.dependency_overrides.clear()


def test_weekly_review_generation_deterministic_without_ai() -> None:
    db = _FakeSupabase()
    db.store["tasks"] = [
        {"id": "t1", "user_id": "user-1", "title": "Finished task", "status": "done"},
        {"id": "t2", "user_id": "user-1", "title": "Late task", "status": "todo", "due_at": "2020-01-01T00:00:00Z"},
    ]
    fake_user = AuthenticatedUser(id="user-1", email="u@example.com", access_token="tok", supabase=db)  # type: ignore[arg-type]
    app.dependency_overrides[get_current_user] = lambda: fake_user
    app.dependency_overrides[get_settings] = lambda: Settings(ai_provider="none")
    try:
        rev = _request("POST", "/api/v1/automation/reviews/generate", {"review_type": "weekly"})
        assert rev.status_code == 201
        body = rev.json()
        assert body["completed_tasks_count"] == 1
        assert body["overdue_tasks_count"] == 1
        assert body["generated_by"] == "system"

        listed = _request("GET", "/api/v1/automation/reviews")
        assert listed.status_code == 200
        assert len(listed.json()) == 1
    finally:
        app.dependency_overrides.clear()

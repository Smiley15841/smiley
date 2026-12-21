import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from app.core.auth import AuthenticatedUser, get_current_user
from app.main import app


class _FakeResponse:
    def __init__(self, data: list[dict[str, Any]]) -> None:
        self.data = data


class _FakeQuery:
    def __init__(self, store: dict[str, list[dict[str, Any]]], table: str, user_id: str) -> None:
        self._store = store
        self._table = table
        self._user_id = user_id

    def select(self, *_args: Any) -> "_FakeQuery":
        return self

    def execute(self) -> _FakeResponse:
        rows = self._store.get(self._table, [])
        return _FakeResponse([r for r in rows if r.get("user_id") == self._user_id])


class _FakeSupabase:
    def __init__(self, user_id: str = "user-1") -> None:
        self.store: dict[str, list[dict[str, Any]]] = {}
        self.user_id = user_id

    def table(self, name: str) -> _FakeQuery:
        return _FakeQuery(self.store, name, self.user_id)


def _request(method: str, path: str) -> httpx.Response:
    async def _do() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.request(method, path)

    return asyncio.run(asyncio.wait_for(_do(), timeout=5.0))


def test_productivity_analytics_and_schedule_optimizer() -> None:
    db = _FakeSupabase()
    now = datetime.now(timezone.utc)
    db.store["tasks"] = [
        {"id": "t1", "user_id": "user-1", "title": "Done item", "status": "done", "priority": "medium", "estimated_minutes": 30, "actual_minutes": 25},
        {"id": "t2", "user_id": "user-1", "title": "Urgent item", "status": "todo", "priority": "urgent", "estimated_minutes": 45},
    ]
    db.store["projects"] = [
        {"id": "p1", "user_id": "user-1", "status": "active"},
        {"id": "p2", "user_id": "user-1", "status": "blocked"},
    ]
    db.store["calendar_events"] = [
        {
            "id": "e1",
            "user_id": "user-1",
            "title": "Busy block",
            "status": "confirmed",
            "response_status": "accepted",
            "start_at": (now + timedelta(minutes=10)).isoformat(),
            "end_at": (now + timedelta(minutes=70)).isoformat(),
        }
    ]

    fake_user = AuthenticatedUser(id="user-1", email="u@example.com", access_token="tok", supabase=db)  # type: ignore[arg-type]
    app.dependency_overrides[get_current_user] = lambda: fake_user
    try:
        analytics = _request("GET", "/api/v1/analytics/productivity")
        assert analytics.status_code == 200
        a_body = analytics.json()
        assert a_body["total_tasks"] == 2
        assert a_body["completed_tasks"] == 1
        assert a_body["completion_rate_pct"] == 50
        assert a_body["blocked_projects"] == 1

        opt = _request("POST", "/api/v1/analytics/schedule-optimize")
        assert opt.status_code == 200
        o_body = opt.json()
        assert len(o_body["recommended_slots"]) == 1
        assert o_body["recommended_slots"][0]["task_id"] == "t2"
    finally:
        app.dependency_overrides.clear()

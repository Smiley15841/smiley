import asyncio
from datetime import datetime, timezone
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
            row = {"id": f"{self._table}-{len(rows)+1}", "created_at": now, "result": {}, **self._payload}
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


def _request(
    method: str,
    path: str,
    json_body: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    async def _do() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.request(method, path, json=json_body, headers=headers)

    return asyncio.run(asyncio.wait_for(_do(), timeout=5.0))


def test_desktop_agent_pair_whitelist_heartbeat_and_stop() -> None:
    db = _FakeSupabase()
    fake_user = AuthenticatedUser(id="user-1", email="u@example.com", access_token="tok", supabase=db)  # type: ignore[arg-type]
    app.dependency_overrides[get_current_user] = lambda: fake_user
    try:
        pair = _request("POST", "/api/v1/desktop/pair", {"device_name": "Windows-Laptop"})
        assert pair.status_code == 201
        agent_id = pair.json()["agent_id"]
        agent_token = pair.json()["agent_token"]

        # Reject arbitrary/unsupported desktop tool
        bad_cmd = _request(
            "POST",
            "/api/v1/desktop/commands",
            {"agent_id": agent_id, "tool_name": "run_powershell", "arguments": {"cmd": "rm -rf"}},
        )
        assert bad_cmd.status_code == 400

        # Queue whitelisted command
        good_cmd = _request(
            "POST",
            "/api/v1/desktop/commands",
            {"agent_id": agent_id, "tool_name": "open_url", "arguments": {"url": "https://mail.google.com"}},
        )
        assert good_cmd.status_code == 201
        cmd_id = good_cmd.json()["id"]

        # Invalid agent token rejected
        bad_hb = _request(
            "POST",
            "/api/v1/desktop/agent/heartbeat",
            {"agent_id": agent_id, "status": "online"},
            headers={"X-Agent-Token": "wrong-token"},
        )
        assert bad_hb.status_code == 401

        # Valid agent heartbeat polls pending command
        hb = _request(
            "POST",
            "/api/v1/desktop/agent/heartbeat",
            {"agent_id": agent_id, "status": "online", "capabilities": {"apps": ["chrome"]}},
            headers={"X-Agent-Token": agent_token},
        )
        assert hb.status_code == 200
        assert len(hb.json()) == 1
        assert hb.json()[0]["id"] == cmd_id

        # Report completion
        done = _request(
            "POST",
            f"/api/v1/desktop/agent/commands/{cmd_id}/result",
            {"status": "completed", "result": {"url": "https://mail.google.com"}},
            headers={"X-Agent-Id": agent_id, "X-Agent-Token": agent_token},
        )
        assert done.status_code == 200
        assert done.json()["status"] == "completed"

        # Stop all cancels any pending commands
        _request(
            "POST",
            "/api/v1/desktop/commands",
            {"agent_id": agent_id, "tool_name": "new_tab"},
        )
        stop = _request("POST", "/api/v1/desktop/commands/cancel-all")
        assert stop.status_code == 200
        assert stop.json()["cancelled_count"] == 1
    finally:
        app.dependency_overrides.clear()

import asyncio
from datetime import datetime, timezone
from typing import Any

import httpx

from app.ai.base import (
    AIMessage,
    AIProvider,
    AIProviderStatus,
    AIResponse,
    AIToolCall,
    AIToolDefinition,
    AIUsage,
)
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
                "status": "pending" if self._table == "approvals" else self._payload.get("status", "todo"),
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


class _MultiStepMockProvider(AIProvider):
    def __init__(self) -> None:
        self.calls = 0

    def is_configured(self) -> bool:
        return True

    def status(self) -> AIProviderStatus:
        return AIProviderStatus("gemini", "gemini-2.5-flash", True, False, True, "Mock")

    async def generate(
        self,
        messages: list[AIMessage],
        tools: list[AIToolDefinition] | None = None,
        temperature: float = 0.2,
    ) -> AIResponse:
        self.calls += 1
        usage = AIUsage("gemini", "gemini-2.5-flash", 50, 25, 75)
        if self.calls == 1:
            return AIResponse(
                content="",
                usage=usage,
                tool_calls=[
                    AIToolCall(name="search_gmail", arguments={"query": "AskMeKazi"}),
                    AIToolCall(
                        name="draft_email_reply",
                        arguments={
                            "to_email": "daniel@example.com",
                            "subject": "Re: AskMeKazi",
                            "body": "Hi Daniel, following up on AskMeKazi.",
                        },
                    ),
                ],
            )
        return AIResponse(
            content="I found Daniel's email about AskMeKazi and prepared a reply draft for your approval.",
            usage=usage,
        )


def _request(method: str, path: str, json_body: dict[str, Any] | None = None) -> httpx.Response:
    async def _do() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.request(method, path, json=json_body)

    return asyncio.run(asyncio.wait_for(_do(), timeout=5.0))


def test_command_requires_configured_ai() -> None:
    db = _FakeSupabase()
    fake_user = AuthenticatedUser(id="user-1", email="u@example.com", access_token="tok", supabase=db)  # type: ignore[arg-type]
    app.dependency_overrides[get_current_user] = lambda: fake_user
    app.dependency_overrides[get_settings] = lambda: Settings(ai_provider="none")
    try:
        res = _request("POST", "/api/v1/ai/command", {"instruction": "Check my emails"})
        assert res.status_code == 503
    finally:
        app.dependency_overrides.clear()


def test_command_executes_read_and_prepare_tools_and_queues_approval(monkeypatch: Any) -> None:
    db = _FakeSupabase()
    db.store["messages"] = [
        {
            "id": "msg-1",
            "user_id": "user-1",
            "thread_id": "thr-1",
            "sender_name": "Daniel",
            "sender_email": "daniel@example.com",
            "subject": "AskMeKazi update",
            "snippet": "Need API timeline",
            "ai_summary": "Daniel asks for API timeline",
            "category": "needs_reply",
            "needs_reply": True,
            "is_unread": True,
            "received_at": "2026-12-14T10:00:00Z",
        }
    ]

    mock_provider = _MultiStepMockProvider()
    monkeypatch.setattr("app.api.routes.ai.get_ai_provider", lambda _s: mock_provider)

    fake_user = AuthenticatedUser(id="user-1", email="u@example.com", access_token="tok", supabase=db)  # type: ignore[arg-type]
    app.dependency_overrides[get_current_user] = lambda: fake_user
    try:
        res = _request(
            "POST",
            "/api/v1/ai/command",
            {"instruction": "Prepare a response to the latest email about AskMeKazi"},
        )
        assert res.status_code == 200
        body = res.json()
        assert len(body["steps"]) == 2
        assert body["steps"][0]["tool"] == "search_gmail"
        assert body["steps"][0]["category"] == "READ"
        assert body["steps"][1]["tool"] == "draft_email_reply"
        assert body["steps"][1]["category"] == "PREPARE"
        assert len(body["approval_ids"]) == 1
        assert len(db.store["approvals"]) == 1
        assert db.store["approvals"][0]["status"] == "pending"
    finally:
        app.dependency_overrides.clear()

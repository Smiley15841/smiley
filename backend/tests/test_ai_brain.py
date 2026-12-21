import asyncio
from datetime import datetime, timezone
import json
from typing import Any

import httpx

from app.ai.base import (
    AIMessage,
    AIProvider,
    AIProviderStatus,
    AIResponse,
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

    def delete(self) -> "_FakeQuery":
        self._op = "delete"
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
                "id": f"{self._table}-{len(rows) + 1}",
                "created_at": now,
                "updated_at": now,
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
        if self._op == "delete":
            self._store[self._table] = [r for r in rows if r not in matched]
            return _FakeResponse(matched)
        return _FakeResponse([])


class _FakeSupabase:
    def __init__(self, user_id: str = "user-1") -> None:
        self.store: dict[str, list[dict[str, Any]]] = {}
        self.user_id = user_id

    def table(self, name: str) -> _FakeQuery:
        return _FakeQuery(self.store, name, self.user_id)


class _MockAIProvider(AIProvider):
    def __init__(self, response_json: dict[str, Any]) -> None:
        self._response_json = response_json
        self.last_messages: list[AIMessage] = []

    def is_configured(self) -> bool:
        return True

    def status(self) -> AIProviderStatus:
        return AIProviderStatus(
            provider="gemini",
            model="gemini-2.5-flash",
            configured=True,
            is_local=False,
            free_tier_only=True,
            message="Mocked provider",
        )

    async def generate(
        self,
        messages: list[AIMessage],
        tools: list[AIToolDefinition] | None = None,
        temperature: float = 0.2,
    ) -> AIResponse:
        self.last_messages = messages
        return AIResponse(
            content=json.dumps(self._response_json),
            usage=AIUsage(
                provider="gemini",
                model="gemini-2.5-flash",
                prompt_tokens=120,
                completion_tokens=40,
                total_tokens=160,
            ),
        )


def _request(method: str, path: str, json_body: dict[str, Any] | None = None) -> httpx.Response:
    async def _do() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.request(method, path, json=json_body)

    return asyncio.run(asyncio.wait_for(_do(), timeout=5.0))


def test_memories_crud_and_unconfigured_ai_returns_503() -> None:
    db = _FakeSupabase()
    fake_user = AuthenticatedUser(id="user-1", email="u@example.com", access_token="tok", supabase=db)  # type: ignore[arg-type]
    app.dependency_overrides[get_current_user] = lambda: fake_user
    app.dependency_overrides[get_settings] = lambda: Settings(ai_provider="none")
    try:
        mem = _request(
            "POST",
            "/api/v1/ai/memories",
            {
                "source_type": "preference",
                "title": "Sleep schedule",
                "content": "Protect 22:30 to 06:30 for sleep.",
                "tags": ["schedule", "sleep"],
            },
        )
        assert mem.status_code == 201
        mem_id = mem.json()["id"]

        listed = _request("GET", "/api/v1/ai/memories")
        assert listed.status_code == 200
        assert len(listed.json()) == 1

        # Unconfigured AI must return 503 honestly
        parse_res = _request("POST", "/api/v1/ai/parse-task", {"instruction": "Study tonight"})
        assert parse_res.status_code == 503

        brief_res = _request("POST", "/api/v1/ai/briefing")
        assert brief_res.status_code == 503

        assert _request("DELETE", f"/api/v1/ai/memories/{mem_id}").status_code == 204
    finally:
        app.dependency_overrides.clear()


def test_parse_task_and_briefing_with_rag_redaction_and_usage_logging(monkeypatch: Any) -> None:
    db = _FakeSupabase()
    db.store["projects"] = [
        {
            "id": "proj-1",
            "user_id": "user-1",
            "name": "Capstone Thesis",
            "status": "blocked",
            "priority": "high",
            "progress": 40,
            "target_date": "2026-12-18",
            "next_action": "Follow up",
            "blocker_reason": "Lab access",
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
    ]
    db.store["ai_memories"] = [
        {
            "id": "mem-1",
            "user_id": "user-1",
            "source_type": "note",
            "title": "Advisor contact",
            "content": "Dr. Patel email is patel@university.edu",
            "tags": ["capstone"],
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
    ]

    mock_provider = _MockAIProvider(
        {
            "title": "Follow up on Capstone Thesis lab access",
            "priority": "high",
            "due_at": "2026-12-02T17:00:00Z",
            "estimated_minutes": 20,
            "project_id": "proj-1",
            "reasoning": "Matched Capstone Thesis project.",
        }
    )
    monkeypatch.setattr("app.api.routes.ai.get_ai_provider", lambda _settings: mock_provider)

    fake_user = AuthenticatedUser(id="user-1", email="u@example.com", access_token="tok", supabase=db)  # type: ignore[arg-type]
    app.dependency_overrides[get_current_user] = lambda: fake_user
    try:
        parsed = _request(
            "POST",
            "/api/v1/ai/parse-task",
            {"instruction": "Remind me to follow up on Capstone Thesis tomorrow"},
        )
        assert parsed.status_code == 200
        body = parsed.json()
        assert body["project_id"] == "proj-1"
        assert body["project_name"] == "Capstone Thesis"
        assert body["priority"] == "high"
        # Verify PII was redacted before sending context to provider
        user_prompt = mock_provider.last_messages[1].content
        assert "patel@university.edu" not in user_prompt
        assert "[REDACTED_EMAIL]" in user_prompt

        # Now test briefing
        mock_provider._response_json = {
            "summary": "You have 1 blocked project (Capstone Thesis).",
            "recommended_next_action": "Follow up on lab access.",
        }
        briefing = _request("POST", "/api/v1/ai/briefing")
        assert briefing.status_code == 200
        assert briefing.json()["blocked_projects_count"] == 1
        assert len(db.store.get("daily_logs", [])) == 1

        # Verify usage was persisted for both calls
        usage = _request("GET", "/api/v1/ai/usage")
        assert usage.status_code == 200
        assert usage.json()["total_requests"] == 2
        assert usage.json()["total_tokens"] == 320
    finally:
        app.dependency_overrides.clear()

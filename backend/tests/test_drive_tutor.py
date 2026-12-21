import asyncio
from datetime import datetime, timezone
from typing import Any

import httpx

from app.ai.base import AIMessage, AIProvider, AIProviderStatus, AIResponse, AIToolDefinition, AIUsage
from app.ai.tutor import chunk_document_text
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
                "id": f"{self._table}-{len(rows)+1}",
                "created_at": now,
                "last_indexed_at": now,
                "status": "pending" if self._table == "approvals" else "ok",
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


class _MockTutorAI(AIProvider):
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
        usage = AIUsage("gemini", "gemini-2.5-flash", 80, 40, 120)
        if "CAT-style" in messages[0].content:
            return AIResponse(
                content='{"questions": [{"question": "Define thread safety.", "expected_points": "Mutual exclusion"}]}',
                usage=usage,
            )
        return AIResponse(
            content="[From Your Notes] Java Threads allow concurrent execution (Java_Lecture1.txt | Concurrency).",
            usage=usage,
        )


def _request(method: str, path: str, json_body: dict[str, Any] | None = None) -> httpx.Response:
    async def _do() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.request(method, path, json=json_body)

    return asyncio.run(asyncio.wait_for(_do(), timeout=5.0))


def test_chunking_preserves_headings_and_page_markers() -> None:
    text = "# Concurrency\n\n[Page 3] Threads share heap memory.\n\n# Synchronization\n\n[Page 4] Use synchronized blocks."
    chunks = chunk_document_text(text, "Java_Lecture1.txt", chunk_size=70)
    assert len(chunks) >= 2
    assert chunks[0]["heading"] == "Concurrency"
    assert chunks[0]["page_or_slide"] == "[Page 3]"


def test_drive_indexing_tutor_lesson_quiz_and_approval_doc_creation(monkeypatch: Any) -> None:
    db = _FakeSupabase()
    db.store["integrations"] = [
        {"id": "integ-1", "user_id": "user-1", "provider": "google", "status": "connected"}
    ]

    async def _fake_token(_sb: Any, _s: Any, **_kwargs: Any) -> str:
        return "tok"

    async def _fake_download(_tok: str, *, file_id: str, mime_type: str) -> str:
        return "# Concurrency\n\n[Page 1] Java threads run concurrently inside the JVM."

    monkeypatch.setattr("app.api.routes.drive_tutor.get_valid_google_access_token", _fake_token)
    monkeypatch.setattr("app.api.routes.drive_tutor.download_drive_file_text", _fake_download)
    monkeypatch.setattr("app.api.routes.drive_tutor.get_ai_provider", lambda _s: _MockTutorAI())

    fake_user = AuthenticatedUser(id="user-1", email="u@example.com", access_token="tok", supabase=db)  # type: ignore[arg-type]
    app.dependency_overrides[get_current_user] = lambda: fake_user
    try:
        idx = _request(
            "POST",
            "/api/v1/drive/index",
            {
                "integration_id": "integ-1",
                "external_file_id": "file-1",
                "name": "Java_Lecture1.txt",
                "mime_type": "text/plain",
                "modified_time": "2026-12-21T10:00:00Z",
            },
        )
        assert idx.status_code == 200
        assert idx.json()["status"] == "indexed"
        doc_id = idx.json()["document_id"]

        # Re-indexing unchanged modified_time skips re-embedding
        idx2 = _request(
            "POST",
            "/api/v1/drive/index",
            {
                "integration_id": "integ-1",
                "external_file_id": "file-1",
                "name": "Java_Lecture1.txt",
                "mime_type": "text/plain",
                "modified_time": "2026-12-21T10:00:00Z",
            },
        )
        assert idx2.json()["status"] == "unchanged"

        unit = _request(
            "POST",
            "/api/v1/tutor/units",
            {"title": "Java Programming", "document_ids": [doc_id], "topics": ["Concurrency", "Streams"]},
        )
        assert unit.status_code == 201
        unit_id = unit.json()["id"]

        lesson = _request("POST", f"/api/v1/tutor/units/{unit_id}/teach", {})
        assert lesson.status_code == 200
        assert "Java_Lecture1.txt" in lesson.json()["lesson"]
        assert len(lesson.json()["citations"]) >= 1

        quiz = _request("POST", f"/api/v1/tutor/units/{unit_id}/quiz")
        assert quiz.status_code == 200
        assert len(quiz.json()["questions"]) == 1

        prop = _request(
            "POST",
            "/api/v1/drive/propose-create",
            {"integration_id": "integ-1", "title": "Java Revision Notes", "content": "Thread summary"},
        )
        assert prop.status_code == 200
        assert prop.json()["status"] == "pending"
    finally:
        app.dependency_overrides.clear()

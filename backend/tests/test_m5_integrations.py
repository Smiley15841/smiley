import asyncio
from datetime import datetime, timezone
from typing import Any

import httpx

from app.api.routes.expanded_integrations import GitHubRepoSummaryOut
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

    def execute(self) -> _FakeResponse:
        rows = self._store.setdefault(self._table, [])
        now = datetime.now(timezone.utc).isoformat()
        if self._op == "insert":
            row = {
                "id": f"{self._table}-{len(rows)+1}",
                "created_at": now,
                "updated_at": now,
                "status": "pending" if self._table == "approvals" else "open",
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
            return _FakeResponse(matched)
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


def test_github_repo_monitoring_and_whatsapp_approval_workflow(monkeypatch: Any) -> None:
    db = _FakeSupabase()
    sent_wa: list[dict[str, Any]] = []

    async def _fake_gh(_owner: str, _repo: str, _tok: str = "") -> GitHubRepoSummaryOut:
        return GitHubRepoSummaryOut(
            full_name="acme/smiley",
            description="Test repo",
            open_issues_count=3,
            stargazers_count=10,
            default_branch="main",
            recent_issues=[{"number": 1, "title": "Fix bug", "is_pr": False, "url": "https://github.com/acme/smiley/issues/1"}],
        )

    async def _fake_wa(**kwargs: Any) -> dict[str, Any]:
        sent_wa.append(kwargs)
        return {"messages": [{"id": "wamid.123"}]}

    monkeypatch.setattr("app.api.routes.expanded_integrations.fetch_github_repo_overview", _fake_gh)
    monkeypatch.setattr("app.api.routes.approvals.send_whatsapp_message", _fake_wa)

    fake_user = AuthenticatedUser(id="user-1", email="u@example.com", access_token="tok", supabase=db)  # type: ignore[arg-type]
    app.dependency_overrides[get_current_user] = lambda: fake_user
    app.dependency_overrides[get_settings] = lambda: Settings(
        whatsapp_access_token="wa-tok",
        whatsapp_phone_number_id="123456",
        whatsapp_verify_token="verify-me",
    )
    try:
        gh = _request("GET", "/api/v1/integrations/github/repo?owner=acme&repo=smiley")
        assert gh.status_code == 200
        assert gh.json()["open_issues_count"] == 3

        wa_status = _request("GET", "/api/v1/integrations/whatsapp/status")
        assert wa_status.status_code == 200
        assert wa_status.json()["configured"] is True

        wh = _request(
            "GET",
            "/api/v1/integrations/whatsapp/webhook?hub.mode=subscribe&hub.verify_token=verify-me&hub.challenge=999",
        )
        assert wh.status_code == 200
        assert wh.text == "999"

        draft = _request(
            "POST",
            "/api/v1/integrations/whatsapp/draft-message",
            {"to_phone": "+15551234567", "message": "Hello from Smiley"},
        )
        assert draft.status_code == 200
        apr_id = draft.json()["approval_id"]
        assert len(sent_wa) == 0

        assert _request("POST", f"/api/v1/approvals/{apr_id}/decide", {"decision": "approved"}).status_code == 200
        exec_res = _request("POST", f"/api/v1/approvals/{apr_id}/execute")
        assert exec_res.status_code == 200
        assert exec_res.json()["status"] == "executed"
        assert len(sent_wa) == 1
    finally:
        app.dependency_overrides.clear()

import asyncio
from datetime import datetime, timezone
from typing import Any

import httpx

from app.core.auth import AuthenticatedUser, get_current_user
from app.core.config import Settings, get_settings
from app.integrations.google_oauth import create_signed_state, verify_signed_state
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

    def order(self, *_args: Any, **_kwargs: Any) -> "_FakeQuery":
        return self

    def execute(self) -> _FakeResponse:
        rows = self._store.setdefault(self._table, [])
        now = datetime.now(timezone.utc).isoformat()
        if self._op == "insert":
            row = {"id": f"{self._table}-{len(rows)+1}", "created_at": now, **self._payload}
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
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test", follow_redirects=False
        ) as client:
            return await client.request(method, path, json=json_body)

    return asyncio.run(asyncio.wait_for(_do(), timeout=5.0))


def test_signed_state_verifies_user_and_rejects_tampering() -> None:
    s = Settings(oauth_state_secret="super-secret-test-key")
    state = create_signed_state("user-1", s)
    assert verify_signed_state(state, "user-1", s) is True
    assert verify_signed_state(state, "user-2", s) is False
    assert verify_signed_state(state + "tamper", "user-1", s) is False


def test_google_status_and_auth_url_when_unconfigured() -> None:
    db = _FakeSupabase()
    fake_user = AuthenticatedUser(id="user-1", email="u@example.com", access_token="tok", supabase=db)  # type: ignore[arg-type]
    app.dependency_overrides[get_current_user] = lambda: fake_user
    app.dependency_overrides[get_settings] = lambda: Settings(
        google_client_id="", google_client_secret=""
    )
    try:
        st = _request("GET", "/api/v1/integrations/google/status")
        assert st.status_code == 200
        assert st.json()["oauth_configured"] is False
        assert st.json()["connected"] is False

        url_res = _request("GET", "/api/v1/integrations/google/auth-url")
        assert url_res.status_code == 503
    finally:
        app.dependency_overrides.clear()


def test_google_exchange_stores_tokens_server_side_and_hides_them_in_status(
    monkeypatch: Any,
) -> None:
    db = _FakeSupabase()
    s = Settings(
        google_client_id="client-id",
        google_client_secret="client-secret",
        oauth_state_secret="state-secret",
    )

    async def _fake_exchange(_code: str, _settings: Settings) -> dict[str, Any]:
        return {
            "access_token": "secret-access-token",
            "refresh_token": "secret-refresh-token",
            "expires_in": 3600,
            "scope": "https://www.googleapis.com/auth/gmail.readonly",
        }

    async def _fake_email(_token: str) -> str:
        return "student@gmail.com"

    monkeypatch.setattr("app.api.routes.integrations.exchange_code_for_tokens", _fake_exchange)
    monkeypatch.setattr("app.api.routes.integrations.fetch_google_email", _fake_email)

    fake_user = AuthenticatedUser(id="user-1", email="u@example.com", access_token="tok", supabase=db)  # type: ignore[arg-type]
    app.dependency_overrides[get_current_user] = lambda: fake_user
    app.dependency_overrides[get_settings] = lambda: s
    try:
        state = create_signed_state("user-1", s)
        ex = _request(
            "POST",
            "/api/v1/integrations/google/exchange",
            {"code": "auth-code-123", "state": state},
        )
        assert ex.status_code == 200
        body = ex.json()
        assert body["connected"] is True
        assert body["account_email"] == "student@gmail.com"
        assert "access_token" not in body
        assert "refresh_token" not in body

        st = _request("GET", "/api/v1/integrations/google/status")
        assert st.status_code == 200
        assert st.json()["connected"] is True
        assert st.json()["accounts_count"] == 1

        # Connect a second Google account — must NOT overwrite the first account
        async def _fake_email_2(_token: str) -> str:
            return "work@university.edu"

        monkeypatch.setattr("app.api.routes.integrations.fetch_google_email", _fake_email_2)
        state2 = create_signed_state("user-1", s)
        ex2 = _request(
            "POST",
            "/api/v1/integrations/google/exchange",
            {"code": "auth-code-456", "state": state2, "account_label": "University"},
        )
        assert ex2.status_code == 200
        assert ex2.json()["accounts_count"] == 2
        emails = {a["account_email"] for a in ex2.json()["accounts"]}
        assert emails == {"student@gmail.com", "work@university.edu"}

        # Disconnect only the first account; second stays connected
        first_id = next(a["id"] for a in ex2.json()["accounts"] if a["account_email"] == "student@gmail.com")
        disc_one = _request("DELETE", f"/api/v1/integrations/google/accounts/{first_id}")
        assert disc_one.status_code == 200
        assert disc_one.json()["accounts_count"] == 1

        disc = _request("DELETE", "/api/v1/integrations/google")
        assert disc.status_code == 200
        assert disc.json()["connected"] is False
    finally:
        app.dependency_overrides.clear()

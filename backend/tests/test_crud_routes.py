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
                "status": "pending" if self._table == "approvals" else self._payload.get("status", "active"),
                **self._payload,
            }
            if self._table == "tasks" and "source" not in row:
                row["source"] = "manual"
            if self._table == "projects" and "progress" not in row:
                row["progress"] = 0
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
    def __init__(self, store: dict[str, list[dict[str, Any]]] | None = None, user_id: str = "user-1") -> None:
        self.store: dict[str, list[dict[str, Any]]] = store if store is not None else {}
        self.user_id = user_id

    def table(self, name: str) -> _FakeQuery:
        return _FakeQuery(self.store, name, self.user_id)


def _request(method: str, path: str, json_body: dict[str, Any] | None = None) -> httpx.Response:
    async def _do() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.request(method, path, json=json_body)

    return asyncio.run(asyncio.wait_for(_do(), timeout=5.0))


def test_crud_endpoints_require_authentication() -> None:
    for path in ("/api/v1/projects", "/api/v1/tasks", "/api/v1/approvals", "/api/v1/activity"):
        resp = _request("GET", path)
        assert resp.status_code in (401, 403)


def test_projects_and_tasks_crud_logs_activity() -> None:
    db = _FakeSupabase(user_id="user-1")
    fake_user = AuthenticatedUser(id="user-1", email="u@example.com", access_token="tok", supabase=db)  # type: ignore[arg-type]
    app.dependency_overrides[get_current_user] = lambda: fake_user
    try:
        proj = _request("POST", "/api/v1/projects", {"name": "Capstone", "priority": "high"})
        assert proj.status_code == 201
        proj_id = proj.json()["id"]

        task = _request(
            "POST",
            "/api/v1/tasks",
            {
                "title": "Draft outline",
                "project_id": proj_id,
                "priority": "urgent",
                "due_at": "2026-12-05T15:00:00Z",
            },
        )
        assert task.status_code == 201
        assert task.json()["due_at"] is not None
        task_id = task.json()["id"]

        done = _request("PATCH", f"/api/v1/tasks/{task_id}", {"status": "done"})
        assert done.status_code == 200
        assert done.json()["status"] == "done"
        assert done.json()["completed_at"] is not None

        logs = _request("GET", "/api/v1/activity")
        assert logs.status_code == 200
        actions = [entry["action"] for entry in logs.json()]
        assert "project.created" in actions
        assert "task.created" in actions
        assert "task.completed" in actions
    finally:
        app.dependency_overrides.clear()


def test_project_update_and_delete_with_ownership_and_missing_checks() -> None:
    shared_store: dict[str, list[dict[str, Any]]] = {}
    user_a = AuthenticatedUser(
        id="user-a",
        email="a@example.com",
        access_token="tok-a",
        supabase=_FakeSupabase(shared_store, "user-a"),  # type: ignore[arg-type]
    )
    user_b = AuthenticatedUser(
        id="user-b",
        email="b@example.com",
        access_token="tok-b",
        supabase=_FakeSupabase(shared_store, "user-b"),  # type: ignore[arg-type]
    )

    try:
        app.dependency_overrides[get_current_user] = lambda: user_a
        created = _request("POST", "/api/v1/projects", {"name": "Alpha", "priority": "medium"})
        assert created.status_code == 201
        proj_id = created.json()["id"]

        # Empty PATCH rejected
        empty_patch = _request("PATCH", f"/api/v1/projects/{proj_id}", {})
        assert empty_patch.status_code == 400

        # Valid PATCH updates project
        patched = _request(
            "PATCH",
            f"/api/v1/projects/{proj_id}",
            {"status": "blocked", "progress": 45, "blocker_reason": "Waiting on review"},
        )
        assert patched.status_code == 200
        assert patched.json()["status"] == "blocked"
        assert patched.json()["progress"] == 45
        assert patched.json()["blocker_reason"] == "Waiting on review"

        # User B cannot update or delete User A's project
        app.dependency_overrides[get_current_user] = lambda: user_b
        assert _request("PATCH", f"/api/v1/projects/{proj_id}", {"name": "Hijack"}).status_code == 404
        assert _request("DELETE", f"/api/v1/projects/{proj_id}").status_code == 404

        # User A deletes project; second delete returns 404
        app.dependency_overrides[get_current_user] = lambda: user_a
        deleted = _request("DELETE", f"/api/v1/projects/{proj_id}")
        assert deleted.status_code == 204
        assert _request("DELETE", f"/api/v1/projects/{proj_id}").status_code == 404

        logs = _request("GET", "/api/v1/activity")
        actions = [entry["action"] for entry in logs.json()]
        assert "project.updated" in actions
        assert "project.deleted" in actions
    finally:
        app.dependency_overrides.clear()


def test_task_delete_with_ownership_and_missing_checks() -> None:
    shared_store: dict[str, list[dict[str, Any]]] = {}
    user_a = AuthenticatedUser(
        id="user-a",
        email="a@example.com",
        access_token="tok-a",
        supabase=_FakeSupabase(shared_store, "user-a"),  # type: ignore[arg-type]
    )
    user_b = AuthenticatedUser(
        id="user-b",
        email="b@example.com",
        access_token="tok-b",
        supabase=_FakeSupabase(shared_store, "user-b"),  # type: ignore[arg-type]
    )

    try:
        app.dependency_overrides[get_current_user] = lambda: user_a
        created = _request("POST", "/api/v1/tasks", {"title": "Temporary task"})
        assert created.status_code == 201
        task_id = created.json()["id"]

        # User B cannot delete User A's task
        app.dependency_overrides[get_current_user] = lambda: user_b
        assert _request("DELETE", f"/api/v1/tasks/{task_id}").status_code == 404

        # User A deletes task; missing task returns 404
        app.dependency_overrides[get_current_user] = lambda: user_a
        assert _request("DELETE", f"/api/v1/tasks/{task_id}").status_code == 204
        assert _request("DELETE", f"/api/v1/tasks/{task_id}").status_code == 404

        logs = _request("GET", "/api/v1/activity")
        actions = [entry["action"] for entry in logs.json()]
        assert "task.deleted" in actions
    finally:
        app.dependency_overrides.clear()


def test_approval_workflow_hashes_payload_and_prevents_double_decision() -> None:
    db = _FakeSupabase(user_id="user-1")
    fake_user = AuthenticatedUser(id="user-1", email="u@example.com", access_token="tok", supabase=db)  # type: ignore[arg-type]
    app.dependency_overrides[get_current_user] = lambda: fake_user
    try:
        created = _request(
            "POST",
            "/api/v1/approvals",
            {
                "action_type": "send_email",
                "title": "Reply to Dr. Patel",
                "payload": {"to": "patel@university.edu", "subject": "Quota"},
            },
        )
        assert created.status_code == 201
        data = created.json()
        assert data["status"] == "pending"
        assert len(data["payload_hash"]) == 64

        approved = _request(
            "POST",
            f"/api/v1/approvals/{data['id']}/decide",
            {"decision": "approved", "decision_note": "Confirmed quota"},
        )
        assert approved.status_code == 200
        assert approved.json()["status"] == "approved"
        assert approved.json()["decision_note"] == "Confirmed quota"

        second = _request(
            "POST",
            f"/api/v1/approvals/{data['id']}/decide",
            {"decision": "rejected"},
        )
        assert second.status_code == 409
    finally:
        app.dependency_overrides.clear()

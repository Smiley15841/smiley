"""Smiley 2.0 Operator, Policy, Hybrid Coordination, Desktop Safety & Drive Scope Tests."""

from dataclasses import dataclass, field
import io
import json
import sys
from pathlib import Path
from typing import Any
from uuid import uuid4
import httpx
import pytest

from app.ai.base import AIMessage, AIProvider, AIProviderStatus, AIResponse, AIToolDefinition, AIUsage
from app.ai.policy import get_action_policy
from app.core.auth import AuthenticatedUser, get_current_user
from app.core.config import Settings, get_settings
from app.integrations.google_drive import _extract_pdf_bytes, _extract_xlsx_bytes
from app.integrations.google_oauth import scopes_for_services
from app.main import create_app


class FakeOperatorTable:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows
        self._op = "select"
        self._filters: list[tuple[str, Any]] = []
        self._payload: Any = None
        self._order: tuple[str, bool] | None = None
        self._limit: int | None = None

    def select(self, *_a: Any) -> "FakeOperatorTable":
        self._op = "select"
        return self

    def insert(self, payload: Any) -> "FakeOperatorTable":
        self._op = "insert"
        self._payload = payload
        return self

    def update(self, payload: dict[str, Any]) -> "FakeOperatorTable":
        self._op = "update"
        self._payload = payload
        return self

    def delete(self) -> "FakeOperatorTable":
        self._op = "delete"
        return self

    def eq(self, col: str, val: Any) -> "FakeOperatorTable":
        self._filters.append((col, val))
        return self

    def order(self, col: str, desc: bool = False) -> "FakeOperatorTable":
        self._order = (col, desc)
        return self

    def limit(self, n: int) -> "FakeOperatorTable":
        self._limit = n
        return self

    def execute(self) -> Any:
        class Res:
            def __init__(self, data: list[dict[str, Any]]) -> None:
                self.data = data

        if self._op == "insert":
            items = self._payload if isinstance(self._payload, list) else [self._payload]
            inserted = []
            for item in items:
                row = {"id": item.get("id") or str(uuid4()), "created_at": "2026-12-26T10:00:00Z", "updated_at": "2026-12-26T10:00:00Z", **item}
                self._rows.append(row)
                inserted.append(row)
            return Res(inserted)

        matched = [r for r in self._rows if all(r.get(c) == v for c, v in self._filters)]
        if self._op == "update":
            for r in matched:
                r.update(self._payload)
            return Res(matched)
        if self._op == "delete":
            for r in matched:
                self._rows.remove(r)
            return Res(matched)

        if self._order:
            col, desc = self._order
            matched = sorted(matched, key=lambda r: str(r.get(col) or ""), reverse=desc)
        if self._limit is not None:
            matched = matched[: self._limit]
        return Res(matched)


@dataclass
class FakeOperatorSupabase:
    tables: dict[str, list[dict[str, Any]]] = field(
        default_factory=lambda: {
            "operator_tasks": [],
            "operator_steps": [],
            "approvals": [],
            "desktop_agents": [{"id": "agent-1", "user_id": "u-1", "device_name": "WinLaptop", "token_hash": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855", "status": "online", "paused": False}],
            "desktop_commands": [],
            "projects": [{"id": "p-1", "name": "Smiley", "status": "active", "next_action": "Fix Gmail 403"}],
            "messages": [{"id": "m-1", "sender_name": "Dan", "sender_email": "dan@example.com", "subject": "Smiley 403", "snippet": "Check Gmail scopes"}],
            "activity_logs": [],
            "ai_usage_logs": [],
            "ai_memories": [],
        }
    )

    def table(self, name: str) -> FakeOperatorTable:
        return FakeOperatorTable(self.tables.setdefault(name, []))


class FakePlannerAI(AIProvider):
    def is_configured(self) -> bool:
        return True

    def status(self) -> AIProviderStatus:
        return AIProviderStatus(
            provider="gemini",
            model="gemini-2.5-flash",
            configured=True,
            is_local=False,
            free_tier_only=True,
            message="ok",
        )

    async def generate(self, messages: list[AIMessage], *, tools: list[AIToolDefinition] | None = None, temperature: float = 0.2) -> AIResponse:
        plan = {
            "objective": "Inspect Gmail & local Smiley project, then draft reply",
            "steps": [
                {"title": "Search Gmail for Dan", "tool_name": "search_gmail", "arguments": {"query": "Dan"}, "depends_on": []},
                {"title": "Open Smiley in VS Code", "tool_name": "desktop_control", "arguments": {"action": "open_vscode_project", "arguments": {"path": "C:\\Users\\SKYLAND\\.gemini\\antigravity\\scratch\\smiley"}}, "depends_on": [0]},
                {"title": "Draft reply to Dan", "tool_name": "draft_email_reply", "arguments": {"to_email": "dan@example.com", "subject": "Re: Smiley 403", "body": "Checked and fixed."}, "depends_on": [1]},
            ],
        }
        return AIResponse(
            content=json.dumps(plan),
            usage=AIUsage(provider="gemini", model="gemini-2.5-flash", prompt_tokens=10, completion_tokens=20, total_tokens=30),
        )


def test_action_policy_enforces_individual_approval_on_sensitive_actions() -> None:
    assert get_action_policy("search_gmail").approval_scope == "none"
    assert get_action_policy("desktop_control", {"action": "open_vscode_project"}).approval_scope == "task"
    assert get_action_policy("draft_email_reply").requires_individual_approval is True
    assert get_action_policy("desktop_control", {"action": "delete_file"}).requires_individual_approval is True
    assert get_action_policy("desktop_control", {"action": "git_push_or_deploy"}).requires_individual_approval is True


def test_drive_oauth_scopes_include_readonly_and_file() -> None:
    scopes = scopes_for_services(["drive"])
    assert "https://www.googleapis.com/auth/drive.readonly" in scopes
    assert "https://www.googleapis.com/auth/drive.file" in scopes
    assert "https://www.googleapis.com/auth/drive.metadata.readonly" not in scopes


def test_xlsx_extraction_preserves_sheet_and_rows() -> None:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Grades"
    ws.append(["Unit", "Score"])
    ws.append(["Vector Analysis", 92])
    buf = io.BytesIO()
    wb.save(buf)
    text = _extract_xlsx_bytes(buf.getvalue())
    assert "[Sheet: Grades]" in text
    assert "Vector Analysis | 92" in text


@pytest.mark.anyio
async def test_hybrid_cloud_local_orchestration_lifecycle_and_idempotency(monkeypatch: pytest.MonkeyPatch) -> None:
    import hashlib
    fake_sb = FakeOperatorSupabase()
    raw_agent_token = "test-agent-token"
    fake_sb.tables["desktop_agents"][0]["token_hash"] = hashlib.sha256(raw_agent_token.encode()).hexdigest()

    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(id="u-1", email="u@example.com", access_token="tok", supabase=fake_sb)  # type: ignore[arg-type]
    app.dependency_overrides[get_settings] = lambda: Settings(supabase_url="https://x.supabase.co", supabase_publishable_key="k")
    monkeypatch.setattr("app.api.routes.operator.get_ai_provider", lambda _s: FakePlannerAI())

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # 1. Create hybrid operator task -> pauses for Task-Level Approval
        r1 = await client.post("/api/v1/operator/tasks", json={"instruction": "Check Dan's email, open Smiley in VS Code, draft reply", "execution_mode": "visible", "idempotency_key": "idem-1"})
        assert r1.status_code == 201
        t1 = r1.json()
        assert t1["status"] == "AWAITING_TASK_APPROVAL"
        assert len(t1["steps"]) == 3

        # 2. Idempotency key prevents duplicate task creation
        r_dup = await client.post("/api/v1/operator/tasks", json={"instruction": "Check Dan's email", "execution_mode": "visible", "idempotency_key": "idem-1"})
        assert r_dup.json()["id"] == t1["id"]

        # 3. Approve plan -> runs cloud READ step 0, dispatches local step 1 -> WAITING_FOR_LOCAL_AGENT
        r2 = await client.post(f"/api/v1/operator/tasks/{t1['id']}/approve-plan")
        assert r2.status_code == 200
        t2 = r2.json()
        assert t2["status"] == "WAITING_FOR_LOCAL_AGENT"
        assert t2["steps"][0]["status"] == "completed"
        assert t2["steps"][1]["status"] == "waiting_local"
        cmd_id = t2["steps"][1]["desktop_command_id"]
        assert cmd_id

        # 4. Desktop agent reports completion -> automatically advances to sensitive step 2 -> AWAITING_ACTION_APPROVAL
        r3 = await client.post(
            f"/api/v1/desktop/agent/commands/{cmd_id}/result",
            headers={"X-Agent-Id": "agent-1", "X-Agent-Token": raw_agent_token},
            json={"status": "completed", "result": {"opened_in_vscode": "smiley"}},
        )
        assert r3.status_code == 200

        r4 = await client.get(f"/api/v1/operator/tasks/{t1['id']}")
        t4 = r4.json()
        assert t4["status"] == "AWAITING_ACTION_APPROVAL"
        assert t4["steps"][1]["status"] == "completed"
        assert t4["steps"][2]["status"] == "awaiting_approval"
        assert t4["steps"][2]["approval_id"]


def test_desktop_agent_blocks_path_traversal_and_arbitrary_commands() -> None:
    agent_dir = str(Path(__file__).resolve().parents[2] / "desktop_agent")
    if agent_dir not in sys.path:
        sys.path.insert(0, agent_dir)
    import agent as desktop_agent

    with pytest.raises(ValueError, match="outside SMILEY_ALLOWED_ROOTS"):
        desktop_agent._resolve_safe_path("C:\\Windows\\System32\\drivers\\etc\\hosts")

    with pytest.raises(ValueError, match="not in ALLOWED_DEV_COMMANDS"):
        desktop_agent.execute_command("run_dev_command", {"command": "powershell -Command rm -rf"})

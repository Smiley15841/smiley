"""Tests for Smiley 2.0 Universal Integration Hub, Media Routes & Specialized Agents."""

from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4
import httpx
import pytest

from app.ai.agents import select_agent_for_tool
from app.core.auth import AuthenticatedUser, get_current_user
from app.core.config import Settings, get_settings
from app.main import create_app


class FakeHubTable:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows
        self._op = "select"
        self._filters: list[tuple[str, Any]] = []
        self._payload: Any = None

    def select(self, *_a: Any) -> "FakeHubTable":
        self._op = "select"
        return self

    def insert(self, payload: Any) -> "FakeHubTable":
        self._op = "insert"
        self._payload = payload
        return self

    def delete(self) -> "FakeHubTable":
        self._op = "delete"
        return self

    def eq(self, col: str, val: Any) -> "FakeHubTable":
        self._filters.append((col, val))
        return self

    def order(self, *_a: Any, **_kw: Any) -> "FakeHubTable":
        return self

    def limit(self, *_a: Any) -> "FakeHubTable":
        return self

    def execute(self) -> Any:
        class Res:
            def __init__(self, data: list[dict[str, Any]]) -> None:
                self.data = data

        if self._op == "insert":
            row = {"id": str(uuid4()), "created_at": "2026-12-26T12:00:00Z", **self._payload}
            self._rows.append(row)
            return Res([row])
        matched = [r for r in self._rows if all(r.get(c) == v for c, v in self._filters)]
        if self._op == "delete":
            for r in matched:
                self._rows.remove(r)
        return Res(matched)


@dataclass
class FakeHubSupabase:
    tables: dict[str, list[dict[str, Any]]] = field(
        default_factory=lambda: {
            "integrations": [{"id": "int-1", "provider": "google", "account_email": "me@gmail.com", "status": "connected", "scopes": ["drive.readonly"]}],
            "desktop_agents": [],
            "github_repos": [{"id": "gh-1", "owner": "smiley", "repo": "core", "label": "Smiley"}],
            "ai_memories": [],
            "activity_logs": [],
        }
    )

    def table(self, name: str) -> FakeHubTable:
        return FakeHubTable(self.tables.setdefault(name, []))


def test_specialized_agent_routing() -> None:
    assert select_agent_for_tool("search_gmail").id == "communication"
    assert select_agent_for_tool("search_youtube_lessons").id == "media"
    assert select_agent_for_tool("desktop_control").id == "computer_control"
    assert select_agent_for_tool("check_github_repo").id == "development"


@pytest.mark.anyio
async def test_hub_discovery_and_media_learning_queue() -> None:
    fake_sb = FakeHubSupabase()
    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(id="u-1", email="u@example.com", access_token="tok", supabase=fake_sb)  # type: ignore[arg-type]
    app.dependency_overrides[get_settings] = lambda: Settings(
        supabase_url="https://x.supabase.co",
        supabase_publishable_key="k",
        google_client_id="gid",
        google_client_secret="gsec",
    )

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        r_hub = await client.get("/api/v1/hub/connectors")
        assert r_hub.status_code == 200
        connectors = {c["provider_id"]: c for c in r_hub.json()}
        assert connectors["google"]["status"] == "connected"
        assert connectors["youtube"]["status"] == "not_configured"
        assert connectors["outlook"]["status"] == "planned"

        # Unconfigured YouTube returns 503 honestly
        r_yt = await client.get("/api/v1/media/youtube/search?q=python")
        assert r_yt.status_code == 503

        # Learning queue CRUD works
        r_add = await client.post("/api/v1/media/learning-queue", json={"title": "Python Decorators", "url": "https://youtube.com/watch?v=1", "source": "youtube", "topic": "Python"})
        assert r_add.status_code == 201
        item_id = r_add.json()["id"]

        r_list = await client.get("/api/v1/media/learning-queue")
        assert r_list.status_code == 200
        assert len(r_list.json()) == 1
        assert r_list.json()[0]["title"] == "Python Decorators"

        r_del = await client.delete(f"/api/v1/media/learning-queue/{item_id}")
        assert r_del.status_code == 204

import asyncio
from unittest.mock import MagicMock

import httpx

from app.core.auth import AuthenticatedUser, get_current_user
from app.main import app


def _get(path: str, timeout: float = 5.0) -> httpx.Response:
    """Run an in-process ASGI GET request with a strict timeout."""

    async def _do() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get(path)

    return asyncio.run(asyncio.wait_for(_do(), timeout=timeout))


def test_health_check() -> None:
    response = _get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "smiley-api"


def test_me_requires_authentication() -> None:
    response = _get("/api/v1/me")
    assert response.status_code in (401, 403)


def test_me_returns_authenticated_user() -> None:
    fake_user = AuthenticatedUser(
        id="user-123",
        email="owner@example.com",
        access_token="fake-token",
        supabase=MagicMock(),
    )
    app.dependency_overrides[get_current_user] = lambda: fake_user
    try:
        response = _get("/api/v1/me")
        assert response.status_code == 200
        assert response.json() == {"id": "user-123", "email": "owner@example.com"}
    finally:
        app.dependency_overrides.clear()

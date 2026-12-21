import asyncio
from unittest.mock import MagicMock

import httpx
import pytest

from app.ai.base import AIMessage, AIProviderNotConfiguredError
from app.ai.factory import get_ai_provider
from app.ai.memory import sanitize_for_external_provider
from app.core.auth import AuthenticatedUser, get_current_user
from app.core.config import Settings, get_settings
from app.main import app


def _get(path: str, timeout: float = 5.0) -> httpx.Response:
    async def _do() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get(path)

    return asyncio.run(asyncio.wait_for(_do(), timeout=timeout))


def test_default_provider_is_unconfigured_and_honest() -> None:
    provider = get_ai_provider(Settings(ai_provider="none"))
    st = provider.status()
    assert st.configured is False
    assert st.provider == "none"
    with pytest.raises(AIProviderNotConfiguredError):
        asyncio.run(provider.generate([AIMessage(role="user", content="Hello")]))


def test_gemini_without_key_reports_not_configured() -> None:
    provider = get_ai_provider(Settings(ai_provider="gemini", gemini_api_key=""))
    st = provider.status()
    assert st.provider == "gemini"
    assert st.configured is False
    assert st.free_tier_only is True


def test_gemini_with_key_reports_configured_without_network_call() -> None:
    provider = get_ai_provider(Settings(ai_provider="gemini", gemini_api_key="test-key"))
    st = provider.status()
    assert st.provider == "gemini"
    assert st.configured is True
    assert st.free_tier_only is True
    assert st.is_local is False


def test_ollama_provider_status() -> None:
    provider = get_ai_provider(
        Settings(ai_provider="ollama", ollama_base_url="http://localhost:11434", ollama_model="llama3.2")
    )
    st = provider.status()
    assert st.provider == "ollama"
    assert st.configured is True
    assert st.is_local is True
    assert st.free_tier_only is True


def test_sanitize_for_external_provider_redacts_pii() -> None:
    text = "Email alice@example.com or call +1 555-123-4567 about Project X."
    cleaned = sanitize_for_external_provider(text)
    assert "alice@example.com" not in cleaned
    assert "555-123-4567" not in cleaned
    assert "[REDACTED_EMAIL]" in cleaned
    assert "[REDACTED_PHONE]" in cleaned


def test_ai_status_endpoint_requires_auth_and_returns_status() -> None:
    unauth = _get("/api/v1/ai/status")
    assert unauth.status_code in (401, 403)

    fake_user = AuthenticatedUser(
        id="user-123",
        email="owner@example.com",
        access_token="fake-token",
        supabase=MagicMock(),
    )
    app.dependency_overrides[get_current_user] = lambda: fake_user
    app.dependency_overrides[get_settings] = lambda: Settings(ai_provider="none")
    try:
        resp = _get("/api/v1/ai/status")
        assert resp.status_code == 200
        body = resp.json()
        assert body["provider"] == "none"
        assert body["configured"] is False
        assert body["free_tier_only"] is True
    finally:
        app.dependency_overrides.clear()

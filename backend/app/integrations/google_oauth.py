from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
import time
from typing import Any
from urllib.parse import urlencode
import httpx

from app.core.config import Settings

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"

SERVICE_SCOPES: dict[str, list[str]] = {
    "gmail": [
        "https://www.googleapis.com/auth/gmail.readonly",
        "https://www.googleapis.com/auth/gmail.compose",
    ],
    "calendar": [
        "https://www.googleapis.com/auth/calendar.events",
    ],
    "drive": [
        "https://www.googleapis.com/auth/drive.readonly",
        "https://www.googleapis.com/auth/drive.file",
    ],
}

GOOGLE_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/userinfo.email",
]


def scopes_for_services(services: list[str] | None) -> list[str]:
    chosen = [s for s in (services or ["gmail", "calendar"]) if s in SERVICE_SCOPES]
    if not chosen:
        chosen = ["gmail", "calendar"]
    scopes = ["https://www.googleapis.com/auth/userinfo.email"]
    for svc in chosen:
        for sc in SERVICE_SCOPES[svc]:
            if sc not in scopes:
                scopes.append(sc)
    return scopes

_FALLBACK_STATE_KEY = secrets.token_hex(32)


def is_google_oauth_configured(settings: Settings) -> bool:
    return bool(settings.google_client_id.strip() and settings.google_client_secret.strip())


def _state_secret(settings: Settings) -> bytes:
    raw = (
        settings.oauth_state_secret.strip()
        or settings.google_client_secret.strip()
        or _FALLBACK_STATE_KEY
    )
    return raw.encode("utf-8")


def create_signed_state(user_id: str, settings: Settings, ttl_seconds: int = 600) -> str:
    exp = int(time.time()) + ttl_seconds
    nonce = secrets.token_hex(8)
    payload = f"{user_id}:{exp}:{nonce}"
    sig = hmac.new(_state_secret(settings), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}:{sig}"


def verify_signed_state(state: str, expected_user_id: str, settings: Settings) -> bool:
    parts = state.split(":")
    if len(parts) != 4:
        return False
    user_id, exp_str, nonce, sig = parts
    if user_id != expected_user_id:
        return False
    try:
        exp = int(exp_str)
    except ValueError:
        return False
    if exp < int(time.time()):
        return False
    payload = f"{user_id}:{exp_str}:{nonce}"
    expected_sig = hmac.new(
        _state_secret(settings), payload.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(sig, expected_sig)


def build_google_auth_url(
    user_id: str, settings: Settings, services: list[str] | None = None
) -> str:
    state = create_signed_state(user_id, settings)
    params = {
        "client_id": settings.google_client_id.strip(),
        "redirect_uri": settings.google_redirect_uri.strip(),
        "response_type": "code",
        "scope": " ".join(scopes_for_services(services)),
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


async def exchange_code_for_tokens(code: str, settings: Settings) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": settings.google_client_id.strip(),
                "client_secret": settings.google_client_secret.strip(),
                "redirect_uri": settings.google_redirect_uri.strip(),
                "grant_type": "authorization_code",
            },
        )
        resp.raise_for_status()
        return resp.json()


async def fetch_google_email(access_token: str) -> str | None:
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {access_token}"},
        )
        resp.raise_for_status()
        return resp.json().get("email")


async def refresh_google_access_token(refresh_token: str, settings: Settings) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "refresh_token": refresh_token,
                "client_id": settings.google_client_id.strip(),
                "client_secret": settings.google_client_secret.strip(),
                "grant_type": "refresh_token",
            },
        )
        resp.raise_for_status()
        return resp.json()


def compute_expiry_iso(expires_in: int | None) -> str | None:
    if not expires_in:
        return None
    return (datetime.now(timezone.utc) + timedelta(seconds=int(expires_in))).isoformat()

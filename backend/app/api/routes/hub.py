"""Universal Integration Hub API routes (Capability Discovery & Health Testing)."""

from typing import Any
from fastapi import APIRouter, Depends, HTTPException

from app.core.auth import AuthenticatedUser, get_current_user
from app.core.config import Settings, get_settings
from app.integrations.google_api import get_valid_google_access_token
from app.integrations.google_drive import list_drive_files
from app.integrations.hub import ConnectorSpec, discover_connectors
from app.integrations.media import search_spotify_catalog, search_youtube_videos

router = APIRouter(prefix="/api/v1/hub", tags=["integration-hub"])


@router.get("/connectors", response_model=list[ConnectorSpec])
def list_connectors(
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> list[ConnectorSpec]:
    return discover_connectors(current_user.supabase, settings)


@router.post("/connectors/{provider_id}/test")
async def test_connector(
    provider_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    if provider_id == "google":
        try:
            token = await get_valid_google_access_token(current_user.supabase, settings)
            files = await list_drive_files(token, page_size=1)
            return {"provider_id": "google", "ok": True, "detail": f"Google OAuth & Drive access verified ({len(files)} file(s) visible)."}
        except Exception as exc:
            return {"provider_id": "google", "ok": False, "detail": str(exc)}

    if provider_id == "youtube":
        try:
            vids = await search_youtube_videos(api_key=settings.youtube_api_key, query="Python tutorial", max_results=1)
            return {"provider_id": "youtube", "ok": True, "detail": f"YouTube Data API v3 reachable ({len(vids)} result)."}
        except Exception as exc:
            return {"provider_id": "youtube", "ok": False, "detail": str(exc)}

    if provider_id == "spotify":
        try:
            tracks = await search_spotify_catalog(
                client_id=settings.spotify_client_id,
                client_secret=settings.spotify_client_secret,
                query="focus",
                limit=1,
            )
            return {"provider_id": "spotify", "ok": True, "detail": f"Spotify Web API reachable ({len(tracks)} result)."}
        except Exception as exc:
            return {"provider_id": "spotify", "ok": False, "detail": str(exc)}

    if provider_id == "windows_desktop":
        agents = current_user.supabase.table("desktop_agents").select("id,device_name,status").execute().data or []
        if not agents:
            return {"provider_id": "windows_desktop", "ok": False, "detail": "No paired Windows Desktop Agent."}
        return {"provider_id": "windows_desktop", "ok": True, "detail": f"Paired agent: {agents[0].get('device_name')} ({agents[0].get('status')})."}

    if provider_id == "github":
        return {"provider_id": "github", "ok": True, "detail": "GitHub REST API ready (token configured)." if settings.github_token.strip() else "GitHub REST API ready (public repos)."}

    if provider_id == "whatsapp":
        ok = bool(settings.whatsapp_access_token.strip() and settings.whatsapp_phone_number_id.strip())
        return {"provider_id": "whatsapp", "ok": ok, "detail": "WhatsApp Cloud API configured." if ok else "WhatsApp credentials missing in backend/.env."}

    raise HTTPException(status_code=404, detail=f"Unknown connector '{provider_id}'.")

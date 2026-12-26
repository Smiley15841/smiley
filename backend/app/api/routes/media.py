"""Media & Learning Queue API routes (YouTube & Spotify)."""

import json
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.core.audit import record_activity
from app.core.auth import AuthenticatedUser, get_current_user
from app.core.config import Settings, get_settings
from app.integrations.media import (
    MediaIntegrationError,
    search_spotify_catalog,
    search_youtube_videos,
)

router = APIRouter(prefix="/api/v1/media", tags=["media"])


class LearningQueueAddRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=240)
    url: str = Field(..., min_length=1, max_length=500)
    source: str = Field(default="youtube", max_length=40)
    topic: str | None = Field(default=None, max_length=120)


@router.get("/youtube/search")
async def youtube_search(
    q: str = Query(..., min_length=1),
    limit: int = Query(default=5, ge=1, le=10),
    _current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> list[dict[str, Any]]:
    try:
        return await search_youtube_videos(
            api_key=settings.youtube_api_key, query=q, max_results=limit
        )
    except MediaIntegrationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.get("/spotify/search")
async def spotify_search(
    q: str = Query(..., min_length=1),
    limit: int = Query(default=5, ge=1, le=10),
    _current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> list[dict[str, Any]]:
    try:
        return await search_spotify_catalog(
            client_id=settings.spotify_client_id,
            client_secret=settings.spotify_client_secret,
            query=q,
            limit=limit,
        )
    except MediaIntegrationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.get("/learning-queue")
def list_learning_queue(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> list[dict[str, Any]]:
    rows = (
        current_user.supabase.table("ai_memories")
        .select("id,content,created_at")
        .eq("category", "knowledge")
        .order("created_at", desc=True)
        .limit(40)
        .execute()
        .data
        or []
    )
    items: list[dict[str, Any]] = []
    for r in rows:
        raw = str(r.get("content") or "")
        if not raw.startswith("[LEARNING_QUEUE] "):
            continue
        try:
            parsed = json.loads(raw[len("[LEARNING_QUEUE] "):])
            items.append({"id": r["id"], "created_at": r.get("created_at"), **parsed})
        except Exception:
            continue
    return items


@router.post("/learning-queue", status_code=status.HTTP_201_CREATED)
def add_to_learning_queue(
    body: LearningQueueAddRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    payload = body.model_dump()
    content = "[LEARNING_QUEUE] " + json.dumps(payload, separators=(",", ":"))
    rows = (
        current_user.supabase.table("ai_memories")
        .insert({"user_id": current_user.id, "category": "knowledge", "content": content})
        .execute()
        .data
        or []
    )
    if not rows:
        raise HTTPException(status_code=500, detail="Failed to save learning queue item.")
    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="media",
        entity_id=rows[0]["id"],
        action="media.learning_queue_added",
        details={"title": body.title, "source": body.source},
    )
    return {"id": rows[0]["id"], **payload}


@router.delete("/learning-queue/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_from_learning_queue(
    item_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> None:
    current_user.supabase.table("ai_memories").delete().eq("id", item_id).execute()

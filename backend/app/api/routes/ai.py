from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from app.ai.base import AIProviderNotConfiguredError
from app.ai.brain import generate_daily_briefing, parse_natural_language_task
from app.ai.commander import run_assistant_command
from app.ai.factory import get_ai_provider
from app.core.audit import record_activity
from app.core.auth import AuthenticatedUser, get_current_user
from app.core.config import Settings, get_settings
from app.schemas.ai import (
    BriefingOut,
    CommandRequest,
    CommandResponseOut,
    MemoryCreate,
    MemoryOut,
    ParsedTaskOut,
    ParseTaskRequest,
    UsageLogOut,
    UsageSummaryOut,
)

router = APIRouter(prefix="/api/v1/ai", tags=["ai"])


class AIStatusResponse(BaseModel):
    provider: str
    model: str
    configured: bool
    is_local: bool
    free_tier_only: bool
    message: str


@router.get("/status", response_model=AIStatusResponse)
def ai_provider_status(
    _current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> AIStatusResponse:
    """Return honest AI provider configuration status without making external API calls."""
    provider = get_ai_provider(settings)
    st = provider.status()
    return AIStatusResponse(
        provider=st.provider,
        model=st.model,
        configured=st.configured,
        is_local=st.is_local,
        free_tier_only=st.free_tier_only,
        message=st.message,
    )


@router.get("/memories", response_model=list[MemoryOut])
def list_memories(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> list[MemoryOut]:
    res = (
        current_user.supabase.table("ai_memories")
        .select("*")
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
    )
    return [MemoryOut(**row) for row in (res.data or [])]


@router.post("/memories", response_model=MemoryOut, status_code=status.HTTP_201_CREATED)
def create_memory(
    body: MemoryCreate,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> MemoryOut:
    payload = body.model_dump(mode="json", exclude_none=True)
    payload["user_id"] = current_user.id
    res = current_user.supabase.table("ai_memories").insert(payload).execute()
    rows = res.data or []
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save memory.",
        )
    created = MemoryOut(**rows[0])
    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="ai_memory",
        entity_id=created.id,
        action="ai_memory.created",
        details={"title": created.title, "source_type": created.source_type},
    )
    return created


@router.delete("/memories/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_memory(
    memory_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> None:
    res = current_user.supabase.table("ai_memories").delete().eq("id", memory_id).execute()
    if not (res.data or []):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found.")
    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="ai_memory",
        entity_id=memory_id,
        action="ai_memory.deleted",
    )


@router.get("/usage", response_model=UsageSummaryOut)
def get_ai_usage(
    limit: int = Query(default=25, ge=1, le=100),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> UsageSummaryOut:
    res = (
        current_user.supabase.table("ai_usage_logs")
        .select("*")
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
    )
    rows = [UsageLogOut(**row) for row in (res.data or [])]
    return UsageSummaryOut(
        total_requests=len(rows),
        prompt_tokens=sum(r.prompt_tokens for r in rows),
        completion_tokens=sum(r.completion_tokens for r in rows),
        total_tokens=sum(r.total_tokens for r in rows),
        recent_logs=rows,
    )


@router.post("/parse-task", response_model=ParsedTaskOut)
async def parse_task_endpoint(
    body: ParseTaskRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> ParsedTaskOut:
    provider = get_ai_provider(settings)
    try:
        return await parse_natural_language_task(
            provider=provider,
            supabase=current_user.supabase,
            user_id=current_user.id,
            instruction=body.instruction,
        )
    except AIProviderNotConfiguredError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.post("/briefing", response_model=BriefingOut)
async def generate_briefing_endpoint(
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> BriefingOut:
    provider = get_ai_provider(settings)
    try:
        return await generate_daily_briefing(
            provider=provider,
            supabase=current_user.supabase,
            user_id=current_user.id,
        )
    except AIProviderNotConfiguredError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.post("/command", response_model=CommandResponseOut)
async def assistant_command_endpoint(
    body: CommandRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> CommandResponseOut:
    provider = get_ai_provider(settings)
    try:
        return await run_assistant_command(
            provider=provider,
            supabase=current_user.supabase,
            user_id=current_user.id,
            instruction=body.instruction,
            history=[t.model_dump() for t in body.history],
        )
    except AIProviderNotConfiguredError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

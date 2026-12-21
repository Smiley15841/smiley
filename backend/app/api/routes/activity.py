from fastapi import APIRouter, Depends, Query

from app.core.auth import AuthenticatedUser, get_current_user
from app.schemas.activity import ActivityLogOut

router = APIRouter(prefix="/api/v1", tags=["activity"])


@router.get("/activity", response_model=list[ActivityLogOut])
def list_activity_logs(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> list[ActivityLogOut]:
    res = (
        current_user.supabase.table("activity_logs")
        .select("*")
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
    )
    return [ActivityLogOut(**row) for row in (res.data or [])]

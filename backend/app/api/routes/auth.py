from fastapi import APIRouter, Depends

from app.core.auth import AuthenticatedUser, get_current_user
from app.schemas.common import UserOut

router = APIRouter(prefix="/api/v1", tags=["auth"])


@router.get("/me", response_model=UserOut)
def read_current_user(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> UserOut:
    return UserOut(id=current_user.id, email=current_user.email)

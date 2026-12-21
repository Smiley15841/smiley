from dataclasses import dataclass
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from supabase import Client

from app.core.config import Settings, get_settings
from app.core.supabase import get_supabase_client, get_user_supabase_client

bearer_scheme = HTTPBearer(auto_error=True)


@dataclass(frozen=True)
class AuthenticatedUser:
    """Authenticated user identity and user-scoped Supabase client."""

    id: str
    email: str | None
    access_token: str
    supabase: Client


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedUser:
    """Verify the Supabase JWT and return the authenticated user + RLS-scoped client."""
    token = credentials.credentials
    try:
        client = get_supabase_client(settings)
        user_response = client.auth.get_user(token)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
        ) from exc

    user = getattr(user_response, "user", None)
    if user is None or not getattr(user, "id", None):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
        )

    scoped_client = get_user_supabase_client(settings, token)
    return AuthenticatedUser(
        id=str(user.id),
        email=getattr(user, "email", None),
        access_token=token,
        supabase=scoped_client,
    )

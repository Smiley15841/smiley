from urllib.parse import urlencode
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse

from app.core.audit import record_activity
from app.core.auth import AuthenticatedUser, get_current_user
from app.core.config import Settings, get_settings
from app.integrations.google_oauth import (
    GOOGLE_SCOPES,
    build_google_auth_url,
    compute_expiry_iso,
    exchange_code_for_tokens,
    fetch_google_email,
    is_google_oauth_configured,
    verify_signed_state,
)
from app.schemas.integrations import (
    GoogleAccountOut,
    GoogleAuthUrlOut,
    GoogleExchangeRequest,
    GoogleStatusOut,
)

router = APIRouter(prefix="/api/v1/integrations/google", tags=["integrations"])


def _derive_services(scopes: list[str]) -> list[str]:
    joined = " ".join(scopes)
    svcs: list[str] = []
    if "gmail" in joined:
        svcs.append("gmail")
    if "calendar" in joined:
        svcs.append("calendar")
    if "drive" in joined:
        svcs.append("drive")
    return svcs or ["gmail", "calendar"]


def _to_account_out(row: dict) -> GoogleAccountOut:
    scopes = row.get("scopes") or []
    return GoogleAccountOut(
        id=str(row["id"]),
        account_email=row.get("account_email"),
        account_label=row.get("account_label"),
        services=row.get("services") or _derive_services(scopes),
        scopes=scopes,
        status=row.get("status", "disconnected"),
        connected=row.get("status") == "connected",
        last_synced_at=row.get("last_synced_at"),
        gmail_history_id=row.get("gmail_history_id"),
        sync_error=row.get("sync_error"),
    )


@router.get("/accounts", response_model=list[GoogleAccountOut])
def list_google_accounts(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> list[GoogleAccountOut]:
    res = (
        current_user.supabase.table("integrations")
        .select(
            "id,account_email,account_label,services,scopes,status,last_synced_at,gmail_history_id,sync_error"
        )
        .eq("provider", "google")
        .order("created_at")
        .execute()
    )
    return [_to_account_out(r) for r in (res.data or [])]


@router.get("/status", response_model=GoogleStatusOut)
def google_integration_status(
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> GoogleStatusOut:
    configured = is_google_oauth_configured(settings)
    accounts = list_google_accounts(current_user)
    connected_accounts = [a for a in accounts if a.connected]
    if not connected_accounts:
        return GoogleStatusOut(
            oauth_configured=configured,
            connected=False,
            status="disconnected",
            accounts_count=len(accounts),
            accounts=accounts,
        )
    primary = connected_accounts[0]
    return GoogleStatusOut(
        oauth_configured=configured,
        connected=True,
        status="connected",
        account_email=primary.account_email,
        scopes=primary.scopes,
        last_synced_at=primary.last_synced_at,
        gmail_history_id=primary.gmail_history_id,
        sync_error=primary.sync_error,
        accounts_count=len(connected_accounts),
        accounts=accounts,
    )


@router.get("/auth-url", response_model=GoogleAuthUrlOut)
def google_auth_url(
    services: str | None = Query(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> GoogleAuthUrlOut:
    if not is_google_oauth_configured(settings):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET are not configured in the backend environment (Render).",
        )
    svc_list = [s.strip() for s in services.split(",") if s.strip()] if services else None
    return GoogleAuthUrlOut(url=build_google_auth_url(current_user.id, settings, svc_list))


@router.get("/callback")
def google_oauth_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    settings: Settings = Depends(get_settings),
) -> RedirectResponse:
    """Browser redirect target from Google; forwards code/state to the authenticated SPA."""
    base = settings.frontend_url.rstrip("/")
    if error:
        qs = urlencode({"google_error": error})
        return RedirectResponse(url=f"{base}/settings?{qs}")
    if not code or not state:
        qs = urlencode({"google_error": "missing_code_or_state"})
        return RedirectResponse(url=f"{base}/settings?{qs}")
    qs = urlencode({"google_code": code, "google_state": state})
    return RedirectResponse(url=f"{base}/settings?{qs}")


@router.post("/exchange", response_model=GoogleStatusOut)
async def google_exchange_code(
    body: GoogleExchangeRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> GoogleStatusOut:
    if not is_google_oauth_configured(settings):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google OAuth is not configured.",
        )
    if not verify_signed_state(body.state, current_user.id, settings):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired OAuth state.",
        )

    try:
        tokens = await exchange_code_for_tokens(body.code, settings)
        access_token = tokens["access_token"]
        email = await fetch_google_email(access_token)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to exchange Google authorization code.",
        ) from exc

    all_rows = (
        current_user.supabase.table("integrations")
        .select("id,account_email,refresh_token")
        .eq("provider", "google")
        .execute()
        .data
        or []
    )
    existing = [r for r in all_rows if r.get("account_email") == email]
    refresh_token = tokens.get("refresh_token") or (
        existing[0].get("refresh_token") if existing else None
    )
    granted_scopes = (
        tokens.get("scope", "").split() if tokens.get("scope") else GOOGLE_SCOPES
    )
    derived_services = _derive_services(granted_scopes)

    record = {
        "user_id": current_user.id,
        "provider": "google",
        "account_email": email,
        "account_label": body.account_label.strip() if body.account_label else None,
        "services": derived_services,
        "scopes": granted_scopes,
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_expires_at": compute_expiry_iso(tokens.get("expires_in")),
        "status": "connected",
        "sync_error": None,
    }

    if existing:
        current_user.supabase.table("integrations").update(record).eq(
            "id", existing[0]["id"]
        ).execute()
    else:
        current_user.supabase.table("integrations").insert(record).execute()

    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="integration",
        action="integration.google_connected",
        details={"account_email": email, "services": derived_services},
    )
    return google_integration_status(current_user, settings)


@router.delete("/accounts/{integration_id}", response_model=GoogleStatusOut)
def google_disconnect_account(
    integration_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> GoogleStatusOut:
    existing = (
        current_user.supabase.table("integrations")
        .select("id,account_email")
        .eq("id", integration_id)
        .eq("provider", "google")
        .execute()
        .data
        or []
    )
    if not existing:
        raise HTTPException(status_code=404, detail="Google account not found.")

    current_user.supabase.table("integrations").update(
        {
            "status": "disconnected",
            "access_token": None,
            "refresh_token": None,
            "token_expires_at": None,
        }
    ).eq("id", integration_id).execute()
    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="integration",
        entity_id=integration_id,
        action="integration.google_disconnected",
        details={"account_email": existing[0].get("account_email")},
    )
    return google_integration_status(current_user, settings)


@router.delete("", response_model=GoogleStatusOut)
def google_disconnect_all(
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> GoogleStatusOut:
    rows = (
        current_user.supabase.table("integrations")
        .select("id")
        .eq("provider", "google")
        .execute()
        .data
        or []
    )
    for row in rows:
        current_user.supabase.table("integrations").update(
            {
                "status": "disconnected",
                "access_token": None,
                "refresh_token": None,
                "token_expires_at": None,
            }
        ).eq("id", row["id"]).execute()
    if rows:
        record_activity(
            current_user.supabase,
            user_id=current_user.id,
            entity_type="integration",
            action="integration.google_disconnected",
        )
    return google_integration_status(current_user, settings)

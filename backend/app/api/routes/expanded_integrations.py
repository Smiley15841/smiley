import hashlib
import json
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
import httpx
from pydantic import BaseModel, Field

from app.core.audit import record_activity
from app.core.auth import AuthenticatedUser, get_current_user
from app.core.config import Settings, get_settings

router = APIRouter(prefix="/api/v1/integrations", tags=["expanded-integrations"])


class GitHubRepoSummaryOut(BaseModel):
    full_name: str
    description: str | None = None
    open_issues_count: int
    stargazers_count: int
    default_branch: str
    pushed_at: str | None = None
    recent_issues: list[dict[str, Any]] = []


class WhatsAppStatusOut(BaseModel):
    configured: bool
    phone_number_id_set: bool
    message: str


class WhatsAppDraftRequest(BaseModel):
    to_phone: str = Field(..., min_length=6, max_length=32)
    message: str = Field(..., min_length=1, max_length=2000)


class WhatsAppDraftOut(BaseModel):
    approval_id: str
    to_phone: str
    message: str
    status: str


async def fetch_github_repo_overview(
    owner: str, repo: str, github_token: str = ""
) -> GitHubRepoSummaryOut:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "Smiley-ChiefOfStaff"}
    if github_token.strip():
        headers["Authorization"] = f"Bearer {github_token.strip()}"

    async with httpx.AsyncClient(timeout=15.0) as client:
        repo_resp = await client.get(
            f"https://api.github.com/repos/{owner}/{repo}", headers=headers
        )
        if repo_resp.status_code == 404:
            raise HTTPException(status_code=404, detail="GitHub repository not found.")
        repo_resp.raise_for_status()
        r_data = repo_resp.json()

        issues_resp = await client.get(
            f"https://api.github.com/repos/{owner}/{repo}/issues",
            headers=headers,
            params={"state": "open", "per_page": 8},
        )
        issues_resp.raise_for_status()
        issues = [
            {
                "number": it["number"],
                "title": it["title"],
                "is_pr": "pull_request" in it,
                "url": it["html_url"],
                "updated_at": it.get("updated_at"),
            }
            for it in (issues_resp.json() or [])
        ]

    return GitHubRepoSummaryOut(
        full_name=r_data["full_name"],
        description=r_data.get("description"),
        open_issues_count=int(r_data.get("open_issues_count", 0)),
        stargazers_count=int(r_data.get("stargazers_count", 0)),
        default_branch=r_data.get("default_branch", "main"),
        pushed_at=r_data.get("pushed_at"),
        recent_issues=issues,
    )


async def send_whatsapp_message(
    *, access_token: str, phone_number_id: str, to_phone: str, body: str
) -> dict[str, Any]:
    """Send a WhatsApp message via official Meta Cloud API. Only for approved actions."""
    url = f"https://graph.facebook.com/v21.0/{phone_number_id}/messages"
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            url,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            },
            json={
                "messaging_product": "whatsapp",
                "to": to_phone,
                "type": "text",
                "text": {"body": body},
            },
        )
        resp.raise_for_status()
        return resp.json()


class GitHubRepoCreate(BaseModel):
    owner: str = Field(..., min_length=1, max_length=100)
    repo: str = Field(..., min_length=1, max_length=100)
    label: str | None = Field(default=None, max_length=80)


class GitHubRepoOut(BaseModel):
    id: str
    owner: str
    repo: str
    label: str | None = None


@router.get("/github/repos", response_model=list[GitHubRepoOut])
def list_monitored_github_repos(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> list[GitHubRepoOut]:
    rows = (
        current_user.supabase.table("github_repos")
        .select("id,owner,repo,label")
        .order("created_at", desc=True)
        .execute()
        .data
        or []
    )
    return [GitHubRepoOut(**r) for r in rows]


@router.post("/github/repos", response_model=GitHubRepoOut, status_code=status.HTTP_201_CREATED)
def add_monitored_github_repo(
    body: GitHubRepoCreate,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> GitHubRepoOut:
    rows = (
        current_user.supabase.table("github_repos")
        .insert(
            {
                "user_id": current_user.id,
                "owner": body.owner.strip(),
                "repo": body.repo.strip(),
                "label": body.label.strip() if body.label else None,
            }
        )
        .execute()
        .data
        or []
    )
    if not rows:
        raise HTTPException(status_code=500, detail="Failed to add GitHub repo.")
    return GitHubRepoOut(**rows[0])


@router.delete("/github/repos/{repo_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_monitored_github_repo(
    repo_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> None:
    res = current_user.supabase.table("github_repos").delete().eq("id", repo_id).execute()
    if not (res.data or []):
        raise HTTPException(status_code=404, detail="Monitored repository not found.")


@router.get("/github/repo", response_model=GitHubRepoSummaryOut)
async def get_github_repo(
    owner: str = Query(..., min_length=1, max_length=100),
    repo: str = Query(..., min_length=1, max_length=100),
    _current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> GitHubRepoSummaryOut:
    try:
        return await fetch_github_repo_overview(owner.strip(), repo.strip(), settings.github_token)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"GitHub API request failed: {type(exc).__name__}",
        ) from exc


@router.get("/whatsapp/status", response_model=WhatsAppStatusOut)
def get_whatsapp_status(
    _current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> WhatsAppStatusOut:
    configured = bool(
        settings.whatsapp_access_token.strip() and settings.whatsapp_phone_number_id.strip()
    )
    return WhatsAppStatusOut(
        configured=configured,
        phone_number_id_set=bool(settings.whatsapp_phone_number_id.strip()),
        message=(
            "Official WhatsApp Business Cloud API configured."
            if configured
            else "Set WHATSAPP_ACCESS_TOKEN and WHATSAPP_PHONE_NUMBER_ID in the backend environment (Render)."
        ),
    )


@router.get("/whatsapp/messages")
def list_whatsapp_messages(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> list[dict[str, Any]]:
    return (
        current_user.supabase.table("whatsapp_messages")
        .select("*")
        .order("created_at", desc=True)
        .limit(50)
        .execute()
        .data
        or []
    )


@router.get("/whatsapp/webhook")
def verify_whatsapp_webhook(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
    settings: Settings = Depends(get_settings),
) -> Response:
    expected = settings.whatsapp_verify_token.strip()
    if hub_mode == "subscribe" and expected and hub_verify_token == expected and hub_challenge:
        return Response(content=hub_challenge, media_type="text/plain")
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Webhook verification failed.")


@router.post("/whatsapp/draft-message", response_model=WhatsAppDraftOut)
def draft_whatsapp_for_approval(
    body: WhatsAppDraftRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> WhatsAppDraftOut:
    payload = {"to_phone": body.to_phone.strip(), "body": body.message.strip()}
    payload_hash = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    rows = (
        current_user.supabase.table("approvals")
        .insert(
            {
                "user_id": current_user.id,
                "action_type": "send_whatsapp",
                "title": f"Send WhatsApp to {payload['to_phone']}",
                "description": payload["body"][:160],
                "payload": payload,
                "payload_hash": payload_hash,
                "requested_by": "smiley",
            }
        )
        .execute()
        .data
        or []
    )
    if not rows:
        raise HTTPException(status_code=500, detail="Failed to queue WhatsApp approval.")
    apr_id = rows[0]["id"]
    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="approval",
        entity_id=apr_id,
        action="approval.requested",
        actor="smiley",
        details={"action_type": "send_whatsapp", "to_phone": payload["to_phone"]},
    )
    return WhatsAppDraftOut(
        approval_id=apr_id,
        to_phone=payload["to_phone"],
        message=payload["body"],
        status="pending",
    )

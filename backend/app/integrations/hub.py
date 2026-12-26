"""Universal Integration Hub & Capability Discovery for Smiley 2.0."""

from typing import Any, Literal
from pydantic import BaseModel
from supabase import Client

from app.core.config import Settings
from app.integrations.google_oauth import is_google_oauth_configured

ConnectorStatus = Literal["connected", "configured", "not_configured", "error", "planned"]


class ConnectorCapability(BaseModel):
    id: str
    label: str
    category: Literal["READ", "PREPARE", "EXECUTE"]
    requires_approval: bool = False


class ConnectorAccountInfo(BaseModel):
    id: str
    identity: str
    label: str | None = None
    status: str
    last_synced_at: str | None = None
    error: str | None = None


class ConnectorSpec(BaseModel):
    provider_id: str
    display_name: str
    domain: Literal[
        "communications",
        "knowledge",
        "media",
        "development",
        "productivity",
        "computer",
        "smart_environment",
        "automation",
    ]
    auth_type: Literal["oauth2", "api_key", "token", "local_pairing", "planned"]
    supports_multi_account: bool
    status: ConnectorStatus
    status_message: str
    required_scopes: list[str] = []
    capabilities: list[ConnectorCapability] = []
    accounts: list[ConnectorAccountInfo] = []


def discover_connectors(supabase: Client, settings: Settings) -> list[ConnectorSpec]:
    """Return live capability & health inventory across all Smiley 2.0 connectors."""
    google_rows = (
        supabase.table("integrations")
        .select("id,account_email,account_label,status,scopes,last_synced_at,sync_error")
        .eq("provider", "google")
        .execute()
        .data
        or []
    )
    google_connected = [r for r in google_rows if r.get("status") == "connected"]
    google_oauth_ready = is_google_oauth_configured(settings)

    desktop_rows = (
        supabase.table("desktop_agents")
        .select("id,device_name,status,last_seen_at")
        .order("created_at", desc=True)
        .execute()
        .data
        or []
    )

    github_rows = (
        supabase.table("github_repos")
        .select("id,owner,repo,label")
        .execute()
        .data
        or []
    )

    yt_key = (settings.youtube_api_key or "").strip()
    spotify_ready = bool(settings.spotify_client_id.strip() and settings.spotify_client_secret.strip())
    wa_ready = bool(settings.whatsapp_access_token.strip() and settings.whatsapp_phone_number_id.strip())

    connectors: list[ConnectorSpec] = [
        ConnectorSpec(
            provider_id="google",
            display_name="Google Workspace (Gmail, Calendar, Drive)",
            domain="communications",
            auth_type="oauth2",
            supports_multi_account=True,
            status="connected" if google_connected else ("configured" if google_oauth_ready else "not_configured"),
            status_message=(
                f"{len(google_connected)} Google account(s) connected."
                if google_connected
                else ("OAuth ready — connect an account in Integrations." if google_oauth_ready else "Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in backend/.env.")
            ),
            required_scopes=[
                "gmail.readonly", "gmail.compose", "calendar.events", "drive.readonly", "drive.file"
            ],
            capabilities=[
                ConnectorCapability(id="search_gmail", label="Search & read Gmail", category="READ"),
                ConnectorCapability(id="send_email", label="Send Gmail reply", category="EXECUTE", requires_approval=True),
                ConnectorCapability(id="get_calendar_events", label="Read Calendar events", category="READ"),
                ConnectorCapability(id="calendar_event", label="Create/cancel Calendar events", category="EXECUTE", requires_approval=True),
                ConnectorCapability(id="search_drive_notes", label="Browse & index Google Drive", category="READ"),
                ConnectorCapability(id="create_drive_doc", label="Create Google Doc", category="EXECUTE", requires_approval=True),
            ],
            accounts=[
                ConnectorAccountInfo(
                    id=str(r["id"]),
                    identity=str(r.get("account_email") or "Google Account"),
                    label=r.get("account_label"),
                    status=str(r.get("status") or "disconnected"),
                    last_synced_at=r.get("last_synced_at"),
                    error=r.get("sync_error"),
                )
                for r in google_rows
            ],
        ),
        ConnectorSpec(
            provider_id="youtube",
            display_name="YouTube (Educational Discovery & Queues)",
            domain="media",
            auth_type="api_key",
            supports_multi_account=False,
            status="configured" if yt_key else "not_configured",
            status_message="YouTube Data API v3 ready." if yt_key else "Set YOUTUBE_API_KEY in backend/.env for live video search.",
            capabilities=[
                ConnectorCapability(id="search_youtube_lessons", label="Search educational videos & lessons", category="READ"),
                ConnectorCapability(id="manage_learning_queue", label="Organize study learning queue", category="PREPARE"),
            ],
        ),
        ConnectorSpec(
            provider_id="spotify",
            display_name="Spotify (Playlists & Playback)",
            domain="media",
            auth_type="oauth2",
            supports_multi_account=False,
            status="configured" if spotify_ready else "not_configured",
            status_message="Spotify OAuth configured." if spotify_ready else "Set SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET in backend/.env.",
            required_scopes=["user-read-playback-state", "playlist-read-private"],
            capabilities=[
                ConnectorCapability(id="search_spotify", label="Search tracks & podcasts", category="READ"),
                ConnectorCapability(id="playback_status", label="Read current playback state", category="READ"),
            ],
        ),
        ConnectorSpec(
            provider_id="github",
            display_name="GitHub (Repositories, Issues, PRs, Commits)",
            domain="development",
            auth_type="token",
            supports_multi_account=False,
            status="connected" if github_rows else ("configured" if settings.github_token.strip() else "configured"),
            status_message=f"Monitoring {len(github_rows)} repository(ies)." if github_rows else "Public repos ready; add GITHUB_TOKEN for private repos.",
            capabilities=[
                ConnectorCapability(id="check_github_repo", label="Inspect issues, PRs & metadata", category="READ"),
                ConnectorCapability(id="check_github_commits", label="Inspect recent commits & workflow runs", category="READ"),
            ],
            accounts=[
                ConnectorAccountInfo(
                    id=str(r["id"]),
                    identity=f"{r['owner']}/{r['repo']}",
                    label=r.get("label"),
                    status="connected",
                )
                for r in github_rows
            ],
        ),
        ConnectorSpec(
            provider_id="whatsapp",
            display_name="WhatsApp Business Cloud API",
            domain="communications",
            auth_type="token",
            supports_multi_account=False,
            status="connected" if wa_ready else "not_configured",
            status_message="WhatsApp Cloud API ready." if wa_ready else "Set WHATSAPP_ACCESS_TOKEN and WHATSAPP_PHONE_NUMBER_ID in backend/.env.",
            capabilities=[
                ConnectorCapability(id="draft_whatsapp", label="Draft WhatsApp message", category="PREPARE"),
                ConnectorCapability(id="send_whatsapp", label="Send WhatsApp message", category="EXECUTE", requires_approval=True),
            ],
        ),
        ConnectorSpec(
            provider_id="windows_desktop",
            display_name="Windows Desktop Agent (Local OS, VS Code & Browser)",
            domain="computer",
            auth_type="local_pairing",
            supports_multi_account=True,
            status="connected" if desktop_rows else "not_configured",
            status_message=f"{len(desktop_rows)} paired Windows device(s)." if desktop_rows else "Pair your Windows laptop in Settings.",
            capabilities=[
                ConnectorCapability(id="open_vscode_project", label="Open local VS Code project", category="EXECUTE", requires_approval=True),
                ConnectorCapability(id="local_files", label="Search/read/organize local files", category="EXECUTE", requires_approval=True),
                ConnectorCapability(id="run_dev_command", label="Run allowlisted pytest/npm/git", category="EXECUTE", requires_approval=True),
                ConnectorCapability(id="browser_control", label="Playwright browser automation", category="EXECUTE", requires_approval=True),
            ],
            accounts=[
                ConnectorAccountInfo(
                    id=str(r["id"]),
                    identity=str(r.get("device_name") or "Windows PC"),
                    status=str(r.get("status") or "offline"),
                    last_synced_at=r.get("last_seen_at"),
                )
                for r in desktop_rows
            ],
        ),
        # Extensible future connectors (honestly marked planned)
        ConnectorSpec(
            provider_id="outlook",
            display_name="Microsoft Outlook & Calendar",
            domain="communications",
            auth_type="planned",
            supports_multi_account=True,
            status="planned",
            status_message="Planned connector slot in Universal Integration Hub.",
        ),
        ConnectorSpec(
            provider_id="notion",
            display_name="Notion Knowledge & Databases",
            domain="knowledge",
            auth_type="planned",
            supports_multi_account=False,
            status="planned",
            status_message="Planned connector slot in Universal Integration Hub.",
        ),
        ConnectorSpec(
            provider_id="home_assistant",
            display_name="Home Assistant (Smart Environment)",
            domain="smart_environment",
            auth_type="planned",
            supports_multi_account=False,
            status="planned",
            status_message="Future smart-environment expansion slot.",
        ),
    ]
    return connectors

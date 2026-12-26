from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
from typing import Any, Literal
from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field

from app.core.audit import record_activity
from app.core.auth import AuthenticatedUser, get_current_user

router = APIRouter(prefix="/api/v1/desktop", tags=["desktop"])

ALLOWED_DESKTOP_TOOLS = {
    "open_url",
    "new_tab",
    "close_tab",
    "switch_tab",
    "list_tabs",
    "read_page",
    "fill_form",
    "open_app",
    "close_app",
    "switch_window",
    "minimize_window",
    "maximize_window",
    "open_folder",
    "open_vscode_project",
    "search_files",
    "read_file",
    "write_file",
    "organize_files",
    "delete_file",
    "run_dev_command",
    "input_action",
    "capture_screen",
}


def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class PairAgentRequest(BaseModel):
    device_name: str = Field(..., min_length=1, max_length=100)


class PairAgentOut(BaseModel):
    agent_id: str
    device_name: str
    agent_token: str


class AgentStatusOut(BaseModel):
    id: str
    device_name: str
    status: str
    online: bool
    capabilities: dict[str, Any]
    current_operation: str | None = None
    last_seen_at: datetime | None = None


class DesktopCommandCreate(BaseModel):
    agent_id: str
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class DesktopCommandOut(BaseModel):
    id: str
    agent_id: str
    tool_name: str
    arguments: dict[str, Any]
    status: str
    result: dict[str, Any]
    error_message: str | None = None
    created_at: datetime
    completed_at: datetime | None = None


class DesktopOverviewOut(BaseModel):
    agents: list[AgentStatusOut]
    recent_commands: list[DesktopCommandOut]


class AgentHeartbeatRequest(BaseModel):
    agent_id: str
    status: Literal["online", "busy"] = "online"
    capabilities: dict[str, Any] = Field(default_factory=dict)
    current_operation: str | None = None


class CommandResultRequest(BaseModel):
    status: Literal["completed", "failed", "running"]
    result: dict[str, Any] = Field(default_factory=dict)
    error_message: str | None = None


def _verify_agent(
    current_user: AuthenticatedUser, agent_id: str, agent_token: str | None
) -> dict[str, Any]:
    if not agent_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing X-Agent-Token header."
        )
    rows = (
        current_user.supabase.table("desktop_agents")
        .select("*")
        .eq("id", agent_id)
        .execute()
        .data
        or []
    )
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Desktop agent not found.")
    if not hmac.compare_digest(rows[0]["token_hash"], _hash_token(agent_token)):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid agent token.")
    return rows[0]


@router.post("/pair", response_model=PairAgentOut, status_code=status.HTTP_201_CREATED)
def pair_desktop_agent(
    body: PairAgentRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> PairAgentOut:
    raw_token = secrets.token_urlsafe(32)
    rows = (
        current_user.supabase.table("desktop_agents")
        .insert(
            {
                "user_id": current_user.id,
                "device_name": body.device_name.strip(),
                "token_hash": _hash_token(raw_token),
                "status": "offline",
            }
        )
        .execute()
        .data
        or []
    )
    if not rows:
        raise HTTPException(status_code=500, detail="Failed to pair desktop agent.")
    agent_id = rows[0]["id"]
    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="desktop_agent",
        entity_id=agent_id,
        action="desktop.agent_paired",
        details={"device_name": body.device_name.strip()},
    )
    return PairAgentOut(
        agent_id=agent_id,
        device_name=body.device_name.strip(),
        agent_token=raw_token,
    )


@router.get("/status", response_model=DesktopOverviewOut)
def get_desktop_status(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> DesktopOverviewOut:
    now = datetime.now(timezone.utc)
    agent_rows = (
        current_user.supabase.table("desktop_agents")
        .select("id,device_name,status,capabilities,current_operation,last_seen_at")
        .order("created_at", desc=True)
        .execute()
        .data
        or []
    )
    agents: list[AgentStatusOut] = []
    for a in agent_rows:
        online = False
        if a.get("last_seen_at"):
            try:
                seen = datetime.fromisoformat(str(a["last_seen_at"]).replace("Z", "+00:00"))
                if seen.tzinfo is None:
                    seen = seen.replace(tzinfo=timezone.utc)
                online = (now - seen) <= timedelta(seconds=45)
            except ValueError:
                online = False
        agents.append(
            AgentStatusOut(
                id=a["id"],
                device_name=a["device_name"],
                status=a.get("status", "offline") if online else "offline",
                online=online,
                capabilities=a.get("capabilities") or {},
                current_operation=a.get("current_operation") if online else None,
                last_seen_at=a.get("last_seen_at"),
            )
        )

    cmd_rows = (
        current_user.supabase.table("desktop_commands")
        .select("*")
        .order("created_at", desc=True)
        .limit(20)
        .execute()
        .data
        or []
    )
    return DesktopOverviewOut(
        agents=agents,
        recent_commands=[DesktopCommandOut(**c) for c in cmd_rows],
    )


@router.post("/commands", response_model=DesktopCommandOut, status_code=status.HTTP_201_CREATED)
def queue_desktop_command(
    body: DesktopCommandCreate,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> DesktopCommandOut:
    if body.tool_name not in ALLOWED_DESKTOP_TOOLS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported desktop tool '{body.tool_name}'.",
        )
    rows = (
        current_user.supabase.table("desktop_commands")
        .insert(
            {
                "user_id": current_user.id,
                "agent_id": body.agent_id,
                "tool_name": body.tool_name,
                "arguments": body.arguments,
                "status": "pending",
            }
        )
        .execute()
        .data
        or []
    )
    if not rows:
        raise HTTPException(status_code=500, detail="Failed to queue desktop command.")
    cmd = DesktopCommandOut(**rows[0])
    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="desktop_command",
        entity_id=cmd.id,
        action="desktop.command_queued",
        details={"tool_name": cmd.tool_name},
    )
    return cmd


@router.post("/commands/cancel-all")
def cancel_all_desktop_commands(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, int]:
    cancelled = 0
    for st in ("pending", "running"):
        res = (
            current_user.supabase.table("desktop_commands")
            .update({"status": "cancelled", "completed_at": datetime.now(timezone.utc).isoformat()})
            .eq("status", st)
            .execute()
        )
        cancelled += len(res.data or [])
    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="desktop_command",
        action="desktop.commands_cancelled",
        details={"cancelled_count": cancelled},
    )
    return {"cancelled_count": cancelled}


class DesktopModeRequest(BaseModel):
    agent_id: str
    execution_mode: Literal["visible", "background"] = "visible"
    paused: bool = False


@router.post("/mode")
def update_desktop_mode(
    body: DesktopModeRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    res = (
        current_user.supabase.table("desktop_agents")
        .update({"execution_mode": body.execution_mode, "paused": body.paused})
        .eq("id", body.agent_id)
        .execute()
    )
    rows = res.data or []
    if not rows:
        raise HTTPException(status_code=404, detail="Desktop agent not found.")
    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="desktop_agent",
        entity_id=body.agent_id,
        action="desktop.mode_updated",
        details={"execution_mode": body.execution_mode, "paused": body.paused},
    )
    return {"agent_id": body.agent_id, "execution_mode": body.execution_mode, "paused": body.paused}


@router.post("/agent/heartbeat", response_model=list[DesktopCommandOut])
def agent_heartbeat_and_poll(
    body: AgentHeartbeatRequest,
    x_agent_token: str | None = Header(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> list[DesktopCommandOut]:
    agent = _verify_agent(current_user, body.agent_id, x_agent_token)
    current_user.supabase.table("desktop_agents").update(
        {
            "status": body.status,
            "capabilities": body.capabilities,
            "current_operation": body.current_operation,
            "last_seen_at": datetime.now(timezone.utc).isoformat(),
        }
    ).eq("id", body.agent_id).execute()

    if agent.get("paused"):
        return []

    pending = (
        current_user.supabase.table("desktop_commands")
        .select("*")
        .eq("agent_id", body.agent_id)
        .eq("status", "pending")
        .order("created_at")
        .limit(5)
        .execute()
        .data
        or []
    )
    return [DesktopCommandOut(**c) for c in pending]


@router.post("/agent/commands/{command_id}/result", response_model=DesktopCommandOut)
async def report_command_result(
    command_id: str,
    body: CommandResultRequest,
    x_agent_id: str | None = Header(default=None),
    x_agent_token: str | None = Header(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> DesktopCommandOut:
    if not x_agent_id:
        raise HTTPException(status_code=400, detail="Missing X-Agent-Id header.")
    _verify_agent(current_user, x_agent_id, x_agent_token)

    updates: dict[str, Any] = {
        "status": body.status,
        "result": body.result,
        "error_message": body.error_message,
    }
    if body.status in ("completed", "failed"):
        updates["completed_at"] = datetime.now(timezone.utc).isoformat()

    res = (
        current_user.supabase.table("desktop_commands")
        .update(updates)
        .eq("id", command_id)
        .eq("agent_id", x_agent_id)
        .execute()
    )
    rows = res.data or []
    if not rows:
        raise HTTPException(status_code=404, detail="Command not found.")
    cmd = rows[0]

    # Hybrid Cloud+Local coordination: resume linked operator step/task
    if cmd.get("step_id") and body.status in ("completed", "failed"):
        current_user.supabase.table("operator_steps").update(
            {
                "status": body.status,
                "result": body.result,
                "error_message": body.error_message,
                "verified": body.status == "completed",
                "completed_at": datetime.now(timezone.utc).isoformat(),
            }
        ).eq("id", cmd["step_id"]).execute()

        if cmd.get("task_id"):
            from app.ai.orchestrator import advance_operator_task

            await advance_operator_task(
                supabase=current_user.supabase,
                user_id=current_user.id,
                task_id=cmd["task_id"],
            )

    return DesktopCommandOut(**cmd)

"""Modular, permission-tiered AI tool registry (READ / PREPARE / EXECUTE)."""

from dataclasses import dataclass
import hashlib
import json
from typing import Any, Awaitable, Callable, Literal
from supabase import Client

from app.ai.base import AIToolDefinition
from app.core.audit import record_activity

ToolCategory = Literal["READ", "PREPARE", "EXECUTE"]


@dataclass(frozen=True)
class ToolExecutionResult:
    name: str
    category: ToolCategory
    ok: bool
    summary: str
    data: Any = None
    approval_id: str | None = None


@dataclass(frozen=True)
class RegisteredTool:
    name: str
    category: ToolCategory
    description: str
    parameters: dict[str, Any]
    handler: Callable[[Client, str, dict[str, Any]], Awaitable[ToolExecutionResult]]

    def to_definition(self) -> AIToolDefinition:
        return AIToolDefinition(
            name=self.name,
            description=f"[{self.category}] {self.description}",
            parameters=self.parameters,
        )


async def _tool_search_gmail(sb: Client, _uid: str, args: dict[str, Any]) -> ToolExecutionResult:
    q = str(args.get("query") or "").strip().lower()
    box = str(args.get("box") or "all").lower()
    limit = min(max(int(args.get("limit") or 10), 1), 20)

    query = sb.table("messages").select(
        "id,thread_id,sender_name,sender_email,subject,snippet,ai_summary,category,needs_reply,is_unread,received_at"
    ).order("received_at", desc=True).limit(40)
    if box == "unread":
        query = query.eq("is_unread", True)
    elif box == "important":
        query = query.eq("is_important", True)

    rows = query.execute().data or []
    if q:
        rows = [
            r for r in rows
            if q in str(r.get("subject", "")).lower()
            or q in str(r.get("sender_name", "")).lower()
            or q in str(r.get("sender_email", "")).lower()
            or q in str(r.get("snippet", "")).lower()
            or q in str(r.get("body_text", "")).lower()
        ]
    rows = rows[:limit]
    return ToolExecutionResult(
        name="search_gmail",
        category="READ",
        ok=True,
        summary=f"Found {len(rows)} matching email(s).",
        data=rows,
    )


async def _tool_get_gmail_message(sb: Client, _uid: str, args: dict[str, Any]) -> ToolExecutionResult:
    msg_id = str(args.get("message_id") or "").strip()
    if not msg_id:
        return ToolExecutionResult("get_gmail_message", "READ", False, "message_id is required.")
    rows = sb.table("messages").select("*").eq("id", msg_id).execute().data or []
    if not rows:
        return ToolExecutionResult("get_gmail_message", "READ", False, "Message not found.")
    return ToolExecutionResult(
        "get_gmail_message", "READ", True, f"Retrieved message: {rows[0].get('subject')}", rows[0]
    )


async def _tool_get_gmail_thread(sb: Client, _uid: str, args: dict[str, Any]) -> ToolExecutionResult:
    thread_id = str(args.get("thread_id") or "").strip()
    if not thread_id:
        return ToolExecutionResult("get_gmail_thread", "READ", False, "thread_id is required.")
    rows = (
        sb.table("messages")
        .select("id,sender_name,sender_email,subject,body_text,snippet,received_at")
        .eq("thread_id", thread_id)
        .order("received_at")
        .execute()
        .data
        or []
    )
    return ToolExecutionResult(
        "get_gmail_thread", "READ", True, f"Retrieved {len(rows)} message(s) in thread.", rows
    )


async def _tool_get_calendar_events(sb: Client, _uid: str, args: dict[str, Any]) -> ToolExecutionResult:
    limit = min(max(int(args.get("limit") or 15), 1), 30)
    rows = (
        sb.table("calendar_events")
        .select("id,title,start_at,end_at,location,status,response_status")
        .order("start_at")
        .limit(limit)
        .execute()
        .data
        or []
    )
    return ToolExecutionResult(
        "get_calendar_events", "READ", True, f"Retrieved {len(rows)} calendar event(s).", rows
    )


async def _tool_get_projects(sb: Client, _uid: str, args: dict[str, Any]) -> ToolExecutionResult:
    status_filter = args.get("status")
    query = sb.table("projects").select(
        "id,name,status,priority,progress,target_date,next_action,blocker_reason"
    ).order("created_at", desc=True)
    if status_filter:
        query = query.eq("status", str(status_filter))
    rows = query.execute().data or []
    return ToolExecutionResult(
        "get_projects", "READ", True, f"Retrieved {len(rows)} project(s).", rows
    )


async def _tool_get_tasks(sb: Client, _uid: str, args: dict[str, Any]) -> ToolExecutionResult:
    status_filter = args.get("status")
    query = sb.table("tasks").select(
        "id,project_id,title,status,priority,due_at,estimated_minutes"
    ).order("created_at", desc=True).limit(30)
    if status_filter:
        query = query.eq("status", str(status_filter))
    rows = query.execute().data or []
    return ToolExecutionResult("get_tasks", "READ", True, f"Retrieved {len(rows)} task(s).", rows)


async def _tool_create_task(sb: Client, uid: str, args: dict[str, Any]) -> ToolExecutionResult:
    title = str(args.get("title") or "").strip()
    if not title:
        return ToolExecutionResult("create_task", "PREPARE", False, "title is required.")
    priority = str(args.get("priority") or "medium").lower()
    if priority not in ("low", "medium", "high", "urgent"):
        priority = "medium"
    payload: dict[str, Any] = {
        "user_id": uid,
        "title": title[:240],
        "priority": priority,
        "status": "todo",
        "source": "ai",
    }
    if args.get("due_at"):
        payload["due_at"] = str(args["due_at"])
    if args.get("estimated_minutes") is not None:
        payload["estimated_minutes"] = max(0, int(args["estimated_minutes"]))
    if args.get("project_id"):
        payload["project_id"] = str(args["project_id"])

    rows = sb.table("tasks").insert(payload).execute().data or []
    if not rows:
        return ToolExecutionResult("create_task", "PREPARE", False, "Failed to insert task.")
    record_activity(
        sb, user_id=uid, entity_type="task", entity_id=rows[0]["id"],
        action="task.created", actor="smiley", details={"title": title}
    )
    return ToolExecutionResult("create_task", "PREPARE", True, f"Created task: {title}", rows[0])


async def _tool_create_reminder(sb: Client, uid: str, args: dict[str, Any]) -> ToolExecutionResult:
    title = str(args.get("title") or "").strip()
    if not title:
        return ToolExecutionResult("create_reminder", "PREPARE", False, "title is required.")
    payload: dict[str, Any] = {
        "user_id": uid,
        "kind": "reminder",
        "severity": "info",
        "title": title[:200],
        "body": str(args.get("body") or ""),
    }
    if args.get("scheduled_for"):
        payload["scheduled_for"] = str(args["scheduled_for"])
    rows = sb.table("notifications").insert(payload).execute().data or []
    if not rows:
        return ToolExecutionResult("create_reminder", "PREPARE", False, "Failed to create reminder.")
    record_activity(
        sb, user_id=uid, entity_type="notification", entity_id=rows[0]["id"],
        action="reminder.created", actor="smiley", details={"title": title}
    )
    return ToolExecutionResult("create_reminder", "PREPARE", True, f"Scheduled reminder: {title}", rows[0])


async def _tool_draft_email_reply(sb: Client, uid: str, args: dict[str, Any]) -> ToolExecutionResult:
    to_email = str(args.get("to_email") or "").strip()
    subject = str(args.get("subject") or "").strip()
    body = str(args.get("body") or "").strip()
    if not to_email or not subject or not body:
        return ToolExecutionResult(
            "draft_email_reply", "PREPARE", False, "to_email, subject, and body are required."
        )
    payload = {
        "to_email": to_email,
        "subject": subject,
        "body": body,
        "thread_id": args.get("thread_id"),
    }
    payload_hash = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    rows = sb.table("approvals").insert(
        {
            "user_id": uid,
            "action_type": "send_email",
            "title": f"Send email to {to_email}",
            "description": f"Subject: {subject}",
            "payload": payload,
            "payload_hash": payload_hash,
            "requested_by": "smiley",
        }
    ).execute().data or []
    if not rows:
        return ToolExecutionResult("draft_email_reply", "PREPARE", False, "Failed to queue approval.")
    apr_id = rows[0]["id"]
    record_activity(
        sb, user_id=uid, entity_type="approval", entity_id=apr_id,
        action="approval.requested", actor="smiley",
        details={"action_type": "send_email", "to_email": to_email, "subject": subject},
    )
    return ToolExecutionResult(
        "draft_email_reply",
        "PREPARE",
        True,
        f"Prepared email draft to {to_email} for your approval.",
        {"approval_id": apr_id, "to_email": to_email, "subject": subject},
        approval_id=apr_id,
    )


async def _tool_update_task_status(sb: Client, uid: str, args: dict[str, Any]) -> ToolExecutionResult:
    task_id = str(args.get("task_id") or "").strip()
    status_val = str(args.get("status") or "").strip()
    if not task_id or status_val not in ("todo", "in_progress", "blocked", "done", "cancelled"):
        return ToolExecutionResult("update_task_status", "PREPARE", False, "Valid task_id and status required.")
    rows = sb.table("tasks").update({"status": status_val}).eq("id", task_id).execute().data or []
    if not rows:
        return ToolExecutionResult("update_task_status", "PREPARE", False, "Task not found.")
    record_activity(
        sb, user_id=uid, entity_type="task", entity_id=task_id,
        action="task.updated", actor="smiley", details={"status": status_val}
    )
    return ToolExecutionResult("update_task_status", "PREPARE", True, f"Updated task status to {status_val}.", rows[0])


async def _tool_desktop_control(sb: Client, uid: str, args: dict[str, Any]) -> ToolExecutionResult:
    from app.api.routes.desktop import ALLOWED_DESKTOP_TOOLS

    tool_name = str(args.get("action") or "").strip()
    if tool_name not in ALLOWED_DESKTOP_TOOLS:
        return ToolExecutionResult(
            "desktop_control", "PREPARE", False, f"Desktop action '{tool_name}' is not permitted."
        )
    agents = sb.table("desktop_agents").select("id,device_name,status").order("created_at", desc=True).limit(1).execute().data or []
    if not agents:
        return ToolExecutionResult(
            "desktop_control", "PREPARE", False, "No paired Windows Desktop Agent found. Pair one in Settings."
        )
    agent = agents[0]
    cmd_args = args.get("arguments") if isinstance(args.get("arguments"), dict) else {}
    rows = sb.table("desktop_commands").insert(
        {
            "user_id": uid,
            "agent_id": agent["id"],
            "tool_name": tool_name,
            "arguments": cmd_args,
            "status": "pending",
        }
    ).execute().data or []
    if not rows:
        return ToolExecutionResult("desktop_control", "PREPARE", False, "Failed to queue desktop command.")
    record_activity(
        sb, user_id=uid, entity_type="desktop_command", entity_id=rows[0]["id"],
        action="desktop.command_queued", actor="smiley", details={"tool_name": tool_name}
    )
    return ToolExecutionResult(
        "desktop_control",
        "PREPARE",
        True,
        f"Queued '{tool_name}' on {agent['device_name']}.",
        rows[0],
    )


async def _tool_check_github_repo(sb: Client, _uid: str, args: dict[str, Any]) -> ToolExecutionResult:
    from app.api.routes.expanded_integrations import fetch_github_repo_overview
    from app.core.config import get_settings

    owner = str(args.get("owner") or "").strip()
    repo = str(args.get("repo") or "").strip()
    if not owner or not repo:
        repos = sb.table("github_repos").select("owner,repo").limit(5).execute().data or []
        if not repos:
            return ToolExecutionResult("check_github_repo", "READ", False, "owner and repo are required (or add repos in Settings).")
        owner, repo = repos[0]["owner"], repos[0]["repo"]

    summary = await fetch_github_repo_overview(owner, repo, get_settings().github_token)
    return ToolExecutionResult(
        "check_github_repo",
        "READ",
        True,
        f"{summary.full_name}: {summary.open_issues_count} open issues/PRs.",
        summary.model_dump(),
    )


async def _tool_draft_whatsapp(sb: Client, uid: str, args: dict[str, Any]) -> ToolExecutionResult:
    to_phone = str(args.get("to_phone") or "").strip()
    body = str(args.get("message") or "").strip()
    if not to_phone or not body:
        return ToolExecutionResult("draft_whatsapp", "PREPARE", False, "to_phone and message are required.")
    payload = {"to_phone": to_phone, "body": body}
    payload_hash = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    rows = sb.table("approvals").insert(
        {
            "user_id": uid,
            "action_type": "send_whatsapp",
            "title": f"Send WhatsApp to {to_phone}",
            "description": body[:160],
            "payload": payload,
            "payload_hash": payload_hash,
            "requested_by": "smiley",
        }
    ).execute().data or []
    if not rows:
        return ToolExecutionResult("draft_whatsapp", "PREPARE", False, "Failed to queue WhatsApp approval.")
    apr_id = rows[0]["id"]
    record_activity(
        sb, user_id=uid, entity_type="approval", entity_id=apr_id,
        action="approval.requested", actor="smiley",
        details={"action_type": "send_whatsapp", "to_phone": to_phone},
    )
    return ToolExecutionResult(
        "draft_whatsapp", "PREPARE", True, f"Prepared WhatsApp message to {to_phone} for approval.",
        {"approval_id": apr_id}, approval_id=apr_id,
    )


async def _tool_propose_calendar_event(sb: Client, uid: str, args: dict[str, Any]) -> ToolExecutionResult:
    title = str(args.get("title") or "").strip()
    start_at = str(args.get("start_at") or "").strip()
    end_at = str(args.get("end_at") or "").strip()
    if not title or not start_at or not end_at:
        return ToolExecutionResult("propose_calendar_event", "PREPARE", False, "title, start_at, and end_at are required.")
    payload = {"action": "create", "title": title, "start_at": start_at, "end_at": end_at}
    payload_hash = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    rows = sb.table("approvals").insert(
        {
            "user_id": uid,
            "action_type": "calendar_event",
            "title": f"Create calendar event: {title}",
            "description": f"{start_at} to {end_at}",
            "payload": payload,
            "payload_hash": payload_hash,
            "requested_by": "smiley",
        }
    ).execute().data or []
    if not rows:
        return ToolExecutionResult("propose_calendar_event", "PREPARE", False, "Failed to queue calendar approval.")
    apr_id = rows[0]["id"]
    record_activity(
        sb, user_id=uid, entity_type="approval", entity_id=apr_id,
        action="approval.requested", actor="smiley",
        details={"action_type": "calendar_event", "title": title},
    )
    return ToolExecutionResult(
        "propose_calendar_event", "PREPARE", True, f"Proposed calendar event '{title}' for approval.",
        {"approval_id": apr_id}, approval_id=apr_id,
    )


async def _tool_recall_project_context(sb: Client, _uid: str, args: dict[str, Any]) -> ToolExecutionResult:
    q = str(args.get("project_name") or args.get("query") or "").strip().lower()
    projects = sb.table("projects").select("id,name,status,progress,next_action,blocker_reason").limit(20).execute().data or []
    op_tasks = sb.table("operator_tasks").select("id,objective,status,final_report,error_message,updated_at").order("created_at", desc=True).limit(10).execute().data or []
    memories = sb.table("ai_memories").select("category,content,updated_at").limit(15).execute().data or []
    if q:
        projects = [p for p in projects if q in str(p.get("name", "")).lower()]
        op_tasks = [t for t in op_tasks if q in str(t.get("objective", "")).lower() or q in str(t.get("final_report", "")).lower()]
        memories = [m for m in memories if q in str(m.get("content", "")).lower()]
    return ToolExecutionResult(
        "recall_project_context",
        "READ",
        True,
        f"Retrieved {len(projects)} project(s), {len(op_tasks)} operator task(s), and {len(memories)} memory record(s).",
        {"projects": projects, "operator_tasks": op_tasks, "memories": memories},
    )


async def _tool_search_youtube_lessons(_sb: Client, _uid: str, args: dict[str, Any]) -> ToolExecutionResult:
    from app.core.config import get_settings
    from app.integrations.media import MediaIntegrationError, search_youtube_videos

    q = str(args.get("query") or "").strip()
    if not q:
        return ToolExecutionResult("search_youtube_lessons", "READ", False, "query is required.")
    try:
        vids = await search_youtube_videos(
            api_key=get_settings().youtube_api_key,
            query=q,
            max_results=int(args.get("limit") or 3),
        )
        return ToolExecutionResult("search_youtube_lessons", "READ", True, f"Found {len(vids)} YouTube lesson(s).", vids)
    except MediaIntegrationError as exc:
        return ToolExecutionResult("search_youtube_lessons", "READ", False, str(exc))


async def _tool_manage_learning_queue(sb: Client, uid: str, args: dict[str, Any]) -> ToolExecutionResult:
    title = str(args.get("title") or "").strip()
    url = str(args.get("url") or "").strip()
    topic = str(args.get("topic") or "").strip()
    if title and url:
        content = "[LEARNING_QUEUE] " + json.dumps({"title": title, "url": url, "source": "youtube", "topic": topic})
        rows = sb.table("ai_memories").insert({"user_id": uid, "category": "knowledge", "content": content}).execute().data or []
        return ToolExecutionResult("manage_learning_queue", "PREPARE", True, f"Added '{title}' to learning queue.", rows[0] if rows else None)
    rows = sb.table("ai_memories").select("id,content").eq("category", "knowledge").limit(20).execute().data or []
    items = [r["content"] for r in rows if str(r.get("content", "")).startswith("[LEARNING_QUEUE] ")]
    return ToolExecutionResult("manage_learning_queue", "PREPARE", True, f"Learning queue has {len(items)} item(s).", items)


async def _tool_search_spotify(_sb: Client, _uid: str, args: dict[str, Any]) -> ToolExecutionResult:
    from app.core.config import get_settings
    from app.integrations.media import MediaIntegrationError, search_spotify_catalog

    q = str(args.get("query") or "").strip()
    if not q:
        return ToolExecutionResult("search_spotify", "READ", False, "query is required.")
    s = get_settings()
    try:
        tracks = await search_spotify_catalog(client_id=s.spotify_client_id, client_secret=s.spotify_client_secret, query=q)
        return ToolExecutionResult("search_spotify", "READ", True, f"Found {len(tracks)} Spotify item(s).", tracks)
    except MediaIntegrationError as exc:
        return ToolExecutionResult("search_spotify", "READ", False, str(exc))


async def _tool_search_drive_notes(sb: Client, _uid: str, args: dict[str, Any]) -> ToolExecutionResult:
    from app.ai.tutor import search_drive_chunks

    q = str(args.get("query") or "").strip()
    chunks = search_drive_chunks(sb, query=q, limit=5)
    return ToolExecutionResult(
        "search_drive_notes",
        "READ",
        True,
        f"Found {len(chunks)} matching excerpt(s) in indexed Drive notes.",
        [
            {
                "document_name": c.get("document_name"),
                "heading": c.get("heading"),
                "page_or_slide": c.get("page_or_slide"),
                "content": c.get("content", "")[:600],
            }
            for c in chunks
        ],
    )


class ToolRegistry:
    """Registry of validated, permission-tiered tools available to Smiley."""

    def __init__(self) -> None:
        self._tools: dict[str, RegisteredTool] = {}

    def register(self, tool: RegisteredTool) -> None:
        self._tools[tool.name] = tool

    def definitions(self) -> list[AIToolDefinition]:
        return [t.to_definition() for t in self._tools.values()]

    async def execute(
        self, name: str, supabase: Client, user_id: str, args: dict[str, Any]
    ) -> ToolExecutionResult:
        tool = self._tools.get(name)
        if tool is None:
            return ToolExecutionResult(
                name=name,
                category="READ",
                ok=False,
                summary=f"Tool '{name}' is not registered or permitted.",
            )
        return await tool.handler(supabase, user_id, args)


def build_default_tool_registry() -> ToolRegistry:
    reg = ToolRegistry()
    reg.register(
        RegisteredTool(
            name="search_gmail",
            category="READ",
            description="Search synced Gmail messages by keyword, box (all/unread/important), or sender.",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Keyword, sender name, or subject filter"},
                    "box": {"type": "string", "enum": ["all", "unread", "important"]},
                    "limit": {"type": "integer"},
                },
            },
            handler=_tool_search_gmail,
        )
    )
    reg.register(
        RegisteredTool(
            name="get_gmail_message",
            category="READ",
            description="Retrieve the full body and metadata of a specific synced email by message_id.",
            parameters={
                "type": "object",
                "properties": {"message_id": {"type": "string"}},
                "required": ["message_id"],
            },
            handler=_tool_get_gmail_message,
        )
    )
    reg.register(
        RegisteredTool(
            name="get_gmail_thread",
            category="READ",
            description="Retrieve all messages in an email conversation thread by thread_id.",
            parameters={
                "type": "object",
                "properties": {"thread_id": {"type": "string"}},
                "required": ["thread_id"],
            },
            handler=_tool_get_gmail_thread,
        )
    )
    reg.register(
        RegisteredTool(
            name="get_calendar_events",
            category="READ",
            description="Retrieve upcoming synced Google Calendar events.",
            parameters={
                "type": "object",
                "properties": {"limit": {"type": "integer"}},
            },
            handler=_tool_get_calendar_events,
        )
    )
    reg.register(
        RegisteredTool(
            name="get_projects",
            category="READ",
            description="Retrieve user's projects, progress, blockers, and next actions.",
            parameters={
                "type": "object",
                "properties": {
                    "status": {"type": "string", "enum": ["active", "blocked", "on_hold", "completed"]}
                },
            },
            handler=_tool_get_projects,
        )
    )
    reg.register(
        RegisteredTool(
            name="get_tasks",
            category="READ",
            description="Retrieve user's tasks and deadlines.",
            parameters={
                "type": "object",
                "properties": {
                    "status": {"type": "string", "enum": ["todo", "in_progress", "blocked", "done"]}
                },
            },
            handler=_tool_get_tasks,
        )
    )
    reg.register(
        RegisteredTool(
            name="create_task",
            category="PREPARE",
            description="Create a new internal task in the user's workspace.",
            parameters={
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "priority": {"type": "string", "enum": ["low", "medium", "high", "urgent"]},
                    "due_at": {"type": "string", "description": "ISO-8601 UTC timestamp"},
                    "estimated_minutes": {"type": "integer"},
                    "project_id": {"type": "string"},
                },
                "required": ["title"],
            },
            handler=_tool_create_task,
        )
    )
    reg.register(
        RegisteredTool(
            name="create_reminder",
            category="PREPARE",
            description="Create a scheduled reminder notification for the user.",
            parameters={
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "body": {"type": "string"},
                    "scheduled_for": {"type": "string", "description": "ISO-8601 UTC timestamp"},
                },
                "required": ["title"],
            },
            handler=_tool_create_reminder,
        )
    )
    reg.register(
        RegisteredTool(
            name="draft_email_reply",
            category="PREPARE",
            description="Draft an email reply and queue it in Approvals. Never sends without approval.",
            parameters={
                "type": "object",
                "properties": {
                    "to_email": {"type": "string"},
                    "subject": {"type": "string"},
                    "body": {"type": "string"},
                    "thread_id": {"type": "string"},
                },
                "required": ["to_email", "subject", "body"],
            },
            handler=_tool_draft_email_reply,
        )
    )
    reg.register(
        RegisteredTool(
            name="update_task_status",
            category="PREPARE",
            description="Update an existing task's status (todo, in_progress, blocked, done).",
            parameters={
                "type": "object",
                "properties": {
                    "task_id": {"type": "string"},
                    "status": {"type": "string", "enum": ["todo", "in_progress", "blocked", "done"]},
                },
                "required": ["task_id", "status"],
            },
            handler=_tool_update_task_status,
        )
    )
    reg.register(
        RegisteredTool(
            name="desktop_control",
            category="PREPARE",
            description=(
                "Queue a safe, whitelisted computer or browser action on the user's paired Windows Desktop Agent "
                "(e.g., open_url, new_tab, close_tab, switch_tab, open_app, switch_window, open_folder, capture_screen)."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": [
                            "open_url", "new_tab", "close_tab", "switch_tab", "list_tabs",
                            "read_page", "fill_form", "open_app", "close_app", "switch_window",
                            "minimize_window", "maximize_window", "open_folder", "open_vscode_project",
                            "search_files", "read_file", "write_file", "organize_files",
                            "delete_file", "run_dev_command", "input_action", "capture_screen",
                        ],
                    },
                    "arguments": {
                        "type": "object",
                        "description": "Action-specific arguments such as url, app_name, title, or path.",
                    },
                },
                "required": ["action"],
            },
            handler=_tool_desktop_control,
        )
    )
    reg.register(
        RegisteredTool(
            name="check_github_repo",
            category="READ",
            description="Fetch open issues, pull requests, and metadata for a GitHub repository.",
            parameters={
                "type": "object",
                "properties": {
                    "owner": {"type": "string"},
                    "repo": {"type": "string"},
                },
            },
            handler=_tool_check_github_repo,
        )
    )
    reg.register(
        RegisteredTool(
            name="draft_whatsapp",
            category="PREPARE",
            description="Prepare a WhatsApp Business message and queue it in Approvals. Never sends without approval.",
            parameters={
                "type": "object",
                "properties": {
                    "to_phone": {"type": "string"},
                    "message": {"type": "string"},
                },
                "required": ["to_phone", "message"],
            },
            handler=_tool_draft_whatsapp,
        )
    )
    reg.register(
        RegisteredTool(
            name="propose_calendar_event",
            category="PREPARE",
            description="Propose a new Google Calendar event and queue it in Approvals.",
            parameters={
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "start_at": {"type": "string", "description": "ISO-8601 timestamp"},
                    "end_at": {"type": "string", "description": "ISO-8601 timestamp"},
                },
                "required": ["title", "start_at", "end_at"],
            },
            handler=_tool_propose_calendar_event,
        )
    )
    reg.register(
        RegisteredTool(
            name="search_drive_notes",
            category="READ",
            description="Search indexed Google Drive documents and lecture notes with source citations.",
            parameters={
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
            handler=_tool_search_drive_notes,
        )
    )
    reg.register(
        RegisteredTool(
            name="recall_project_context",
            category="READ",
            description="Retrieve past operator tasks, project progress, blockers, and decisions to continue work.",
            parameters={
                "type": "object",
                "properties": {"project_name": {"type": "string"}},
            },
            handler=_tool_recall_project_context,
        )
    )
    reg.register(
        RegisteredTool(
            name="search_youtube_lessons",
            category="READ",
            description="Search YouTube for practical educational videos and tutorials.",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "limit": {"type": "integer"},
                },
                "required": ["query"],
            },
            handler=_tool_search_youtube_lessons,
        )
    )
    reg.register(
        RegisteredTool(
            name="manage_learning_queue",
            category="PREPARE",
            description="Add an educational resource to the user's learning queue or list queued items.",
            parameters={
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "url": {"type": "string"},
                    "topic": {"type": "string"},
                },
            },
            handler=_tool_manage_learning_queue,
        )
    )
    reg.register(
        RegisteredTool(
            name="search_spotify",
            category="READ",
            description="Search Spotify tracks and focus playlists.",
            parameters={
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
            handler=_tool_search_spotify,
        )
    )
    return reg

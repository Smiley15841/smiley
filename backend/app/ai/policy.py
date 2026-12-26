"""Code-enforced Action-Policy Registry for Smiley 2.0.

The LLM cannot override these policies. Every tool operation declares its
category (READ / PREPARE / EXECUTE), environment (cloud / local), approval
scope (none / task / individual), risk level, reversibility, and verification.
"""

from dataclasses import dataclass
from typing import Literal

PolicyCategory = Literal["READ", "PREPARE", "EXECUTE"]
ExecutionEnv = Literal["cloud", "local"]
ApprovalScope = Literal["none", "task", "individual"]
RiskLevel = Literal["low", "medium", "high", "critical"]


@dataclass(frozen=True)
class ActionPolicy:
    name: str
    category: PolicyCategory
    environment: ExecutionEnv
    approval_scope: ApprovalScope
    risk_level: RiskLevel
    reversible: bool
    verification_required: bool
    target_service: str
    consequences: str
    supports_background: bool = True

    @property
    def requires_individual_approval(self) -> bool:
        return self.approval_scope == "individual"

    @property
    def requires_task_approval(self) -> bool:
        return self.approval_scope == "task"


ACTION_POLICIES: dict[str, ActionPolicy] = {
    # --- Cloud READ ---
    "search_gmail": ActionPolicy(
        name="search_gmail", category="READ", environment="cloud", approval_scope="none",
        risk_level="low", reversible=True, verification_required=False,
        target_service="gmail", consequences="Reads synced Gmail messages.",
    ),
    "get_gmail_message": ActionPolicy(
        name="get_gmail_message", category="READ", environment="cloud", approval_scope="none",
        risk_level="low", reversible=True, verification_required=False,
        target_service="gmail", consequences="Reads a single synced email.",
    ),
    "get_gmail_thread": ActionPolicy(
        name="get_gmail_thread", category="READ", environment="cloud", approval_scope="none",
        risk_level="low", reversible=True, verification_required=False,
        target_service="gmail", consequences="Reads an email conversation thread.",
    ),
    "get_calendar_events": ActionPolicy(
        name="get_calendar_events", category="READ", environment="cloud", approval_scope="none",
        risk_level="low", reversible=True, verification_required=False,
        target_service="google_calendar", consequences="Reads upcoming calendar events.",
    ),
    "get_projects": ActionPolicy(
        name="get_projects", category="READ", environment="cloud", approval_scope="none",
        risk_level="low", reversible=True, verification_required=False,
        target_service="smiley_workspace", consequences="Reads user's projects.",
    ),
    "get_tasks": ActionPolicy(
        name="get_tasks", category="READ", environment="cloud", approval_scope="none",
        risk_level="low", reversible=True, verification_required=False,
        target_service="smiley_workspace", consequences="Reads user's tasks.",
    ),
    "check_github_repo": ActionPolicy(
        name="check_github_repo", category="READ", environment="cloud", approval_scope="none",
        risk_level="low", reversible=True, verification_required=False,
        target_service="github", consequences="Reads GitHub repository issues, PRs, and metadata.",
    ),
    "check_github_commits": ActionPolicy(
        name="check_github_commits", category="READ", environment="cloud", approval_scope="none",
        risk_level="low", reversible=True, verification_required=False,
        target_service="github", consequences="Reads recent GitHub commits.",
    ),
    "search_youtube_lessons": ActionPolicy(
        name="search_youtube_lessons", category="READ", environment="cloud", approval_scope="none",
        risk_level="low", reversible=True, verification_required=False,
        target_service="youtube", consequences="Searches YouTube for educational videos.",
    ),
    "manage_learning_queue": ActionPolicy(
        name="manage_learning_queue", category="PREPARE", environment="cloud", approval_scope="none",
        risk_level="low", reversible=True, verification_required=True,
        target_service="youtube", consequences="Adds or lists items in the internal learning queue.",
    ),
    "search_spotify": ActionPolicy(
        name="search_spotify", category="READ", environment="cloud", approval_scope="none",
        risk_level="low", reversible=True, verification_required=False,
        target_service="spotify", consequences="Searches Spotify tracks and podcasts.",
    ),
    "search_drive_notes": ActionPolicy(
        name="search_drive_notes", category="READ", environment="cloud", approval_scope="none",
        risk_level="low", reversible=True, verification_required=False,
        target_service="google_drive", consequences="Searches indexed Drive documents and chunks.",
    ),
    "recall_project_context": ActionPolicy(
        name="recall_project_context", category="READ", environment="cloud", approval_scope="none",
        risk_level="low", reversible=True, verification_required=False,
        target_service="smiley_memory", consequences="Retrieves past operator tasks, decisions, and blockers.",
    ),

    # --- Cloud PREPARE / Internal ---
    "create_task": ActionPolicy(
        name="create_task", category="PREPARE", environment="cloud", approval_scope="none",
        risk_level="low", reversible=True, verification_required=True,
        target_service="smiley_workspace", consequences="Creates an internal task.",
    ),
    "create_reminder": ActionPolicy(
        name="create_reminder", category="PREPARE", environment="cloud", approval_scope="none",
        risk_level="low", reversible=True, verification_required=True,
        target_service="smiley_workspace", consequences="Creates an internal reminder.",
    ),
    "update_task_status": ActionPolicy(
        name="update_task_status", category="PREPARE", environment="cloud", approval_scope="none",
        risk_level="low", reversible=True, verification_required=True,
        target_service="smiley_workspace", consequences="Updates an internal task status.",
    ),

    # --- Cloud Sensitive EXECUTE (ALWAYS Individual Approval) ---
    "draft_email_reply": ActionPolicy(
        name="draft_email_reply", category="EXECUTE", environment="cloud", approval_scope="individual",
        risk_level="high", reversible=False, verification_required=True,
        target_service="gmail", consequences="Sends an email to an external recipient upon approval.",
    ),
    "draft_whatsapp": ActionPolicy(
        name="draft_whatsapp", category="EXECUTE", environment="cloud", approval_scope="individual",
        risk_level="high", reversible=False, verification_required=True,
        target_service="whatsapp", consequences="Sends a WhatsApp Business message upon approval.",
    ),
    "propose_calendar_event": ActionPolicy(
        name="propose_calendar_event", category="EXECUTE", environment="cloud", approval_scope="individual",
        risk_level="medium", reversible=True, verification_required=True,
        target_service="google_calendar", consequences="Creates or modifies a Google Calendar event upon approval.",
    ),
    "propose_drive_doc": ActionPolicy(
        name="propose_drive_doc", category="EXECUTE", environment="cloud", approval_scope="individual",
        risk_level="medium", reversible=True, verification_required=True,
        target_service="google_drive", consequences="Creates a Google Doc in Google Drive upon approval.",
    ),

    # --- Local Desktop / Browser / File / Dev Actions ---
    "desktop:open_app": ActionPolicy(
        name="desktop:open_app", category="EXECUTE", environment="local", approval_scope="task",
        risk_level="low", reversible=True, verification_required=True,
        target_service="windows_desktop", consequences="Launches a whitelisted Windows application.",
        supports_background=False,
    ),
    "desktop:open_folder": ActionPolicy(
        name="desktop:open_folder", category="EXECUTE", environment="local", approval_scope="task",
        risk_level="low", reversible=True, verification_required=True,
        target_service="windows_desktop", consequences="Opens a folder in Windows Explorer.",
        supports_background=False,
    ),
    "desktop:open_vscode_project": ActionPolicy(
        name="desktop:open_vscode_project", category="EXECUTE", environment="local", approval_scope="task",
        risk_level="low", reversible=True, verification_required=True,
        target_service="windows_desktop", consequences="Opens a local project folder in VS Code.",
        supports_background=False,
    ),
    "desktop:switch_window": ActionPolicy(
        name="desktop:switch_window", category="EXECUTE", environment="local", approval_scope="task",
        risk_level="low", reversible=True, verification_required=False,
        target_service="windows_desktop", consequences="Focuses a Windows application window.",
        supports_background=False,
    ),
    "desktop:minimize_window": ActionPolicy(
        name="desktop:minimize_window", category="EXECUTE", environment="local", approval_scope="task",
        risk_level="low", reversible=True, verification_required=False,
        target_service="windows_desktop", consequences="Minimizes a window.",
        supports_background=False,
    ),
    "desktop:maximize_window": ActionPolicy(
        name="desktop:maximize_window", category="EXECUTE", environment="local", approval_scope="task",
        risk_level="low", reversible=True, verification_required=False,
        target_service="windows_desktop", consequences="Maximizes a window.",
        supports_background=False,
    ),
    "desktop:close_app": ActionPolicy(
        name="desktop:close_app", category="EXECUTE", environment="local", approval_scope="individual",
        risk_level="medium", reversible=False, verification_required=True,
        target_service="windows_desktop", consequences="Closes an open Windows application.",
        supports_background=False,
    ),
    "desktop:open_url": ActionPolicy(
        name="desktop:open_url", category="EXECUTE", environment="local", approval_scope="task",
        risk_level="low", reversible=True, verification_required=True,
        target_service="browser", consequences="Opens a URL in the controlled browser.",
        supports_background=True,
    ),
    "desktop:new_tab": ActionPolicy(
        name="desktop:new_tab", category="EXECUTE", environment="local", approval_scope="task",
        risk_level="low", reversible=True, verification_required=False,
        target_service="browser", consequences="Opens a new browser tab.",
        supports_background=True,
    ),
    "desktop:close_tab": ActionPolicy(
        name="desktop:close_tab", category="EXECUTE", environment="local", approval_scope="task",
        risk_level="low", reversible=False, verification_required=False,
        target_service="browser", consequences="Closes the active browser tab.",
        supports_background=True,
    ),
    "desktop:switch_tab": ActionPolicy(
        name="desktop:switch_tab", category="EXECUTE", environment="local", approval_scope="task",
        risk_level="low", reversible=True, verification_required=False,
        target_service="browser", consequences="Switches active browser tab.",
        supports_background=True,
    ),
    "desktop:list_tabs": ActionPolicy(
        name="desktop:list_tabs", category="READ", environment="local", approval_scope="none",
        risk_level="low", reversible=True, verification_required=False,
        target_service="browser", consequences="Lists open browser tabs.",
        supports_background=True,
    ),
    "desktop:read_page": ActionPolicy(
        name="desktop:read_page", category="READ", environment="local", approval_scope="none",
        risk_level="low", reversible=True, verification_required=False,
        target_service="browser", consequences="Reads visible text from the active browser page.",
        supports_background=True,
    ),
    "desktop:fill_form": ActionPolicy(
        name="desktop:fill_form", category="EXECUTE", environment="local", approval_scope="individual",
        risk_level="high", reversible=False, verification_required=True,
        target_service="browser", consequences="Fills or interacts with a web form on the active page.",
        supports_background=False,
    ),
    "desktop:capture_screen": ActionPolicy(
        name="desktop:capture_screen", category="READ", environment="local", approval_scope="none",
        risk_level="low", reversible=True, verification_required=False,
        target_service="windows_desktop", consequences="Captures a screenshot on explicit request.",
        supports_background=False,
    ),
    "desktop:search_files": ActionPolicy(
        name="desktop:search_files", category="READ", environment="local", approval_scope="none",
        risk_level="low", reversible=True, verification_required=False,
        target_service="local_files", consequences="Searches filenames inside authorized local directories.",
        supports_background=True,
    ),
    "desktop:read_file": ActionPolicy(
        name="desktop:read_file", category="READ", environment="local", approval_scope="none",
        risk_level="low", reversible=True, verification_required=False,
        target_service="local_files", consequences="Reads a local file inside authorized directories.",
        supports_background=True,
    ),
    "desktop:write_file": ActionPolicy(
        name="desktop:write_file", category="EXECUTE", environment="local", approval_scope="task",
        risk_level="medium", reversible=True, verification_required=True,
        target_service="local_files", consequences="Creates or modifies a local file inside authorized directories.",
        supports_background=True,
    ),
    "desktop:organize_files": ActionPolicy(
        name="desktop:organize_files", category="EXECUTE", environment="local", approval_scope="task",
        risk_level="medium", reversible=True, verification_required=True,
        target_service="local_files", consequences="Moves, copies, or renames files within authorized directories.",
        supports_background=True,
    ),
    "desktop:delete_file": ActionPolicy(
        name="desktop:delete_file", category="EXECUTE", environment="local", approval_scope="individual",
        risk_level="critical", reversible=False, verification_required=True,
        target_service="local_files", consequences="Permanently deletes a local file.",
        supports_background=True,
    ),
    "desktop:run_dev_command": ActionPolicy(
        name="desktop:run_dev_command", category="EXECUTE", environment="local", approval_scope="task",
        risk_level="medium", reversible=True, verification_required=True,
        target_service="local_dev", consequences="Runs an allowlisted dev command (pytest, npm build/test, git status/diff).",
        supports_background=True,
    ),
    "desktop:git_push_or_deploy": ActionPolicy(
        name="desktop:git_push_or_deploy", category="EXECUTE", environment="local", approval_scope="individual",
        risk_level="critical", reversible=False, verification_required=True,
        target_service="local_dev", consequences="Pushes code or triggers deployment.",
        supports_background=True,
    ),
    "desktop:input_action": ActionPolicy(
        name="desktop:input_action", category="EXECUTE", environment="local", approval_scope="task",
        risk_level="medium", reversible=False, verification_required=False,
        target_service="windows_desktop", consequences="Performs mouse/keyboard/scroll UI interaction.",
        supports_background=False,
    ),
}


def get_action_policy(tool_name: str, arguments: dict | None = None) -> ActionPolicy:
    """Resolve the strict, code-enforced policy for any tool invocation."""
    if tool_name == "desktop_control":
        action = str((arguments or {}).get("action") or "").strip()
        key = f"desktop:{action}"
        if key in ACTION_POLICIES:
            return ACTION_POLICIES[key]
        return ActionPolicy(
            name=key, category="EXECUTE", environment="local", approval_scope="individual",
            risk_level="high", reversible=False, verification_required=True,
            target_service="windows_desktop", consequences=f"Executes local action '{action}'.",
        )
    return ACTION_POLICIES.get(
        tool_name,
        ActionPolicy(
            name=tool_name, category="EXECUTE", environment="cloud", approval_scope="individual",
            risk_level="high", reversible=False, verification_required=True,
            target_service="unknown", consequences=f"Executes unregistered tool '{tool_name}'.",
        ),
    )

"""Specialized internal agent profiles sharing Smiley's central memory and policy engine."""

from dataclasses import dataclass


@dataclass(frozen=True)
class SpecializedAgent:
    id: str
    name: str
    role: str


SPECIALIZED_AGENTS: dict[str, SpecializedAgent] = {
    "research": SpecializedAgent("research", "Research Agent", "Cross-source web, Drive & repository research"),
    "tutor": SpecializedAgent("tutor", "Personal Tutor Agent", "Unit breakdown, lessons, citations & CAT quizzes"),
    "communication": SpecializedAgent("communication", "Communication Agent", "Gmail & WhatsApp triage, summaries & approval-gated replies"),
    "development": SpecializedAgent("development", "Development Agent", "GitHub issues, commits, VS Code & allowlisted dev checks"),
    "productivity": SpecializedAgent("productivity", "Productivity Agent", "Tasks, reminders, calendar conflicts & schedule optimization"),
    "knowledge": SpecializedAgent("knowledge", "Knowledge Agent", "Drive indexing, memory categorization & citations"),
    "media": SpecializedAgent("media", "Media Agent", "YouTube educational discovery, Spotify & learning queues"),
    "computer_control": SpecializedAgent("computer_control", "Computer Control Agent", "Windows Desktop, Playwright browser & local file operations"),
    "project_management": SpecializedAgent("project_management", "Project Management Agent", "Cross-app project status, blockers & next actions"),
}

_TOOL_TO_AGENT: dict[str, str] = {
    "search_gmail": "communication",
    "get_gmail_message": "communication",
    "get_gmail_thread": "communication",
    "draft_email_reply": "communication",
    "draft_whatsapp": "communication",
    "get_calendar_events": "productivity",
    "propose_calendar_event": "productivity",
    "create_task": "productivity",
    "create_reminder": "productivity",
    "update_task_status": "productivity",
    "get_tasks": "productivity",
    "get_projects": "project_management",
    "recall_project_context": "project_management",
    "check_github_repo": "development",
    "check_github_commits": "development",
    "search_drive_notes": "knowledge",
    "search_youtube_lessons": "media",
    "manage_learning_queue": "media",
    "search_spotify": "media",
    "desktop_control": "computer_control",
}


def select_agent_for_tool(tool_name: str) -> SpecializedAgent:
    agent_id = _TOOL_TO_AGENT.get(tool_name, "research")
    return SPECIALIZED_AGENTS[agent_id]

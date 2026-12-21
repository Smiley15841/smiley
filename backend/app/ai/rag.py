"""Supabase-backed Retrieval-Augmented Generation (RAG) context builder."""

from dataclasses import dataclass
from typing import Any
from supabase import Client

from app.ai.memory import sanitize_for_external_provider


@dataclass(frozen=True)
class WorkspaceContextSnapshot:
    projects: list[dict[str, Any]]
    tasks: list[dict[str, Any]]
    approvals: list[dict[str, Any]]
    memories: list[dict[str, Any]]


def _score_memory(memory: dict[str, Any], query_terms: set[str]) -> int:
    if not query_terms:
        return 0
    haystack = f"{memory.get('title', '')} {memory.get('content', '')} {' '.join(memory.get('tags') or [])}".lower()
    return sum(1 for term in query_terms if term in haystack)


def gather_workspace_context(
    supabase: Client,
    query: str = "",
    *,
    memory_limit: int = 8,
    redact_pii: bool = True,
) -> WorkspaceContextSnapshot:
    """Fetch user-owned projects, open tasks, pending approvals, and ranked memories."""
    projects = (
        supabase.table("projects")
        .select("id,name,status,priority,progress,target_date,next_action,blocker_reason")
        .order("created_at", desc=True)
        .limit(20)
        .execute()
        .data
        or []
    )
    tasks = (
        supabase.table("tasks")
        .select("id,project_id,title,status,priority,due_at,estimated_minutes")
        .order("created_at", desc=True)
        .limit(30)
        .execute()
        .data
        or []
    )
    approvals = (
        supabase.table("approvals")
        .select("id,action_type,title,status")
        .order("created_at", desc=True)
        .limit(15)
        .execute()
        .data
        or []
    )
    raw_memories = (
        supabase.table("ai_memories")
        .select("id,source_type,title,content,tags,created_at")
        .order("created_at", desc=True)
        .limit(40)
        .execute()
        .data
        or []
    )

    terms = {t.strip(".,?!:;").lower() for t in query.split() if len(t.strip(".,?!:;")) > 2}
    ranked_memories = sorted(
        raw_memories,
        key=lambda m: _score_memory(m, terms),
        reverse=True,
    )[:memory_limit]

    if redact_pii:
        for mem in ranked_memories:
            mem["title"] = sanitize_for_external_provider(str(mem.get("title", "")))
            mem["content"] = sanitize_for_external_provider(str(mem.get("content", "")))
        for task in tasks:
            task["title"] = sanitize_for_external_provider(str(task.get("title", "")))

    return WorkspaceContextSnapshot(
        projects=projects,
        tasks=tasks,
        approvals=approvals,
        memories=ranked_memories,
    )

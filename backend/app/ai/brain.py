"""Smiley AI Brain service: natural-language task parsing and daily briefings."""

from datetime import date, datetime, timezone
import json
import re
from typing import Any
from supabase import Client

from app.ai.base import AIMessage, AIProvider, AIProviderNotConfiguredError, AIUsage
from app.ai.memory import sanitize_for_external_provider
from app.ai.rag import gather_workspace_context
from app.schemas.ai import BriefingOut, ParsedTaskOut


def _extract_json_object(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1)
    else:
        brace_match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if brace_match:
            cleaned = brace_match.group(0)
    return json.loads(cleaned)


def _persist_usage(supabase: Client, user_id: str, feature: str, usage: AIUsage) -> None:
    supabase.table("ai_usage_logs").insert(
        {
            "user_id": user_id,
            "provider": usage.provider,
            "model": usage.model,
            "feature": feature,
            "prompt_tokens": usage.prompt_tokens,
            "completion_tokens": usage.completion_tokens,
            "total_tokens": usage.total_tokens,
        }
    ).execute()


async def parse_natural_language_task(
    *,
    provider: AIProvider,
    supabase: Client,
    user_id: str,
    instruction: str,
) -> ParsedTaskOut:
    """Parse a natural-language instruction into a structured task proposal using RAG context."""
    if not provider.is_configured():
        raise AIProviderNotConfiguredError(provider.status().message)

    safe_instruction = sanitize_for_external_provider(instruction)
    ctx = gather_workspace_context(supabase, query=safe_instruction, memory_limit=5)
    project_lines = [f"- {p['id']}: {p['name']} ({p['status']})" for p in ctx.projects]
    memory_lines = [f"- {m['title']}: {m['content']}" for m in ctx.memories]

    now_iso = datetime.now(timezone.utc).isoformat()
    system_prompt = (
        "You are Smiley, a precise personal Chief of Staff. "
        "Convert the user's instruction into a single JSON object with keys: "
        'title (string), priority ("low"|"medium"|"high"|"urgent"), '
        "due_at (ISO-8601 UTC string or null), estimated_minutes (integer or null), "
        "project_id (matching UUID/id from context or null), reasoning (short 1-sentence explanation). "
        "Never invent facts not present in the instruction or context. Return ONLY valid JSON."
    )
    user_prompt = (
        f"Current UTC time: {now_iso}\n"
        f"Instruction: {safe_instruction}\n\n"
        f"Active Projects:\n{chr(10).join(project_lines) if project_lines else '(none)'}\n\n"
        f"Relevant Memories:\n{chr(10).join(memory_lines) if memory_lines else '(none)'}"
    )

    resp = await provider.generate(
        [
            AIMessage(role="system", content=system_prompt),
            AIMessage(role="user", content=user_prompt),
        ],
        temperature=0.1,
    )
    _persist_usage(supabase, user_id, "nl_task", resp.usage)

    parsed = _extract_json_object(resp.content)
    project_id = parsed.get("project_id")
    project_name = next((p["name"] for p in ctx.projects if p["id"] == project_id), None)
    if project_name is None:
        project_id = None

    priority = str(parsed.get("priority", "medium")).lower()
    if priority not in ("low", "medium", "high", "urgent"):
        priority = "medium"

    est = parsed.get("estimated_minutes")
    est_int = int(est) if isinstance(est, (int, float)) and est >= 0 else None

    return ParsedTaskOut(
        title=str(parsed.get("title") or instruction.strip())[:240],
        priority=priority,  # type: ignore[arg-type]
        due_at=parsed.get("due_at"),
        estimated_minutes=est_int,
        project_id=project_id,
        project_name=project_name,
        reasoning=str(parsed.get("reasoning") or "Extracted from your instruction."),
        provider=resp.usage.provider,
        model=resp.usage.model,
    )


async def generate_daily_briefing(
    *,
    provider: AIProvider,
    supabase: Client,
    user_id: str,
) -> BriefingOut:
    """Synthesize a factual daily briefing grounded in real DB records and save to daily_logs."""
    if not provider.is_configured():
        raise AIProviderNotConfiguredError(provider.status().message)

    ctx = gather_workspace_context(supabase, query="daily briefing priorities blockers", memory_limit=6)
    open_tasks = [t for t in ctx.tasks if t.get("status") not in ("done", "cancelled")]
    blocked_projects = [p for p in ctx.projects if p.get("status") == "blocked"]
    pending_approvals = [a for a in ctx.approvals if a.get("status") == "pending"]

    system_prompt = (
        "You are Smiley, a calm, precise Chief of Staff. "
        "Return a JSON object with exactly two string keys: "
        'summary (2-3 factual sentences about open tasks, blocked projects, and pending approvals) '
        'and recommended_next_action (1 concrete next step). '
        "Never invent projects, tasks, or progress not present in the context. Return ONLY valid JSON."
    )
    user_prompt = json.dumps(
        {
            "today": date.today().isoformat(),
            "open_tasks": open_tasks[:10],
            "projects": ctx.projects[:10],
            "pending_approvals": pending_approvals[:10],
            "memories": [{"title": m["title"], "content": m["content"]} for m in ctx.memories],
        },
        default=str,
    )

    resp = await provider.generate(
        [
            AIMessage(role="system", content=system_prompt),
            AIMessage(role="user", content=user_prompt),
        ],
        temperature=0.2,
    )
    _persist_usage(supabase, user_id, "daily_briefing", resp.usage)

    parsed = _extract_json_object(resp.content)
    summary = str(parsed.get("summary") or "No summary generated.")
    next_action = str(parsed.get("recommended_next_action") or "Review your top open task.")
    today_str = date.today().isoformat()

    # Persist today's briefing to daily_logs (update if exists, else insert)
    existing = (
        supabase.table("daily_logs")
        .select("id")
        .eq("log_date", today_str)
        .execute()
        .data
        or []
    )
    if existing:
        supabase.table("daily_logs").update({"briefing_summary": summary}).eq("id", existing[0]["id"]).execute()
    else:
        supabase.table("daily_logs").insert(
            {
                "user_id": user_id,
                "log_date": today_str,
                "briefing_summary": summary,
            }
        ).execute()

    return BriefingOut(
        log_date=today_str,
        summary=summary,
        recommended_next_action=next_action,
        open_tasks_count=len(open_tasks),
        blocked_projects_count=len(blocked_projects),
        pending_approvals_count=len(pending_approvals),
        provider=resp.usage.provider,
        model=resp.usage.model,
    )

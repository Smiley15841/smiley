"""Multi-step natural-language command orchestrator using the modular ToolRegistry."""

from datetime import datetime, timezone
import json
from typing import Any
from supabase import Client

from app.ai.base import AIMessage, AIProvider, AIProviderNotConfiguredError
from app.ai.brain import _persist_usage
from app.ai.memory import sanitize_for_external_provider
from app.ai.tools import ToolRegistry, build_default_tool_registry
from app.core.audit import record_activity
from app.schemas.ai import CommandResponseOut, ToolStepOut


async def run_assistant_command(
    *,
    provider: AIProvider,
    supabase: Client,
    user_id: str,
    instruction: str,
    history: list[dict[str, str]] | None = None,
    registry: ToolRegistry | None = None,
    max_steps: int = 4,
) -> CommandResponseOut:
    """Execute a natural-language instruction via bounded multi-step tool calling."""
    if not provider.is_configured():
        raise AIProviderNotConfiguredError(provider.status().message)

    reg = registry or build_default_tool_registry()
    now_iso = datetime.now(timezone.utc).isoformat()
    safe_instruction = sanitize_for_external_provider(instruction)

    messages: list[AIMessage] = [
        AIMessage(
            role="system",
            content=(
                "You are Smiley, a precise, trustworthy Personal Chief of Staff. "
                f"Current UTC time: {now_iso}. "
                "Use the available tools to read authorized information, create tasks/reminders, "
                "or draft email replies for approval. "
                "Never invent emails, events, projects, or completed actions. "
                "Never claim an email was sent — drafting creates a pending approval."
            ),
        )
    ]
    for turn in (history or [])[-6:]:
        role = turn.get("role", "user")
        if role in ("user", "assistant") and turn.get("content"):
            messages.append(
                AIMessage(role=role, content=sanitize_for_external_provider(turn["content"]))
            )
    messages.append(AIMessage(role="user", content=safe_instruction))

    tool_steps: list[ToolStepOut] = []
    approval_ids: list[str] = []
    final_reply = ""
    last_provider = provider.status().provider
    last_model = provider.status().model

    for _step in range(max_steps):
        resp = await provider.generate(messages, tools=reg.definitions(), temperature=0.2)
        _persist_usage(supabase, user_id, "assistant_command", resp.usage)
        last_provider = resp.usage.provider
        last_model = resp.usage.model

        if not resp.tool_calls:
            final_reply = resp.content.strip()
            break

        tool_results_text: list[str] = []
        for tc in resp.tool_calls:
            result = await reg.execute(tc.name, supabase, user_id, tc.arguments)
            tool_steps.append(
                ToolStepOut(
                    tool=result.name,
                    category=result.category,
                    ok=result.ok,
                    summary=result.summary,
                    approval_id=result.approval_id,
                )
            )
            if result.approval_id:
                approval_ids.append(result.approval_id)
            serialized = json.dumps(
                {"tool": result.name, "ok": result.ok, "summary": result.summary, "data": result.data},
                default=str,
            )[:4000]
            tool_results_text.append(sanitize_for_external_provider(serialized))

        messages.append(
            AIMessage(
                role="assistant",
                content=resp.content or f"Executed tools: {', '.join(tc.name for tc in resp.tool_calls)}",
            )
        )
        messages.append(
            AIMessage(
                role="user",
                content="Tool results:\n" + "\n".join(tool_results_text) + "\n\nProvide a clear, factual response to the user.",
            )
        )

    if not final_reply:
        final_reply = (
            "Completed the requested steps: "
            + "; ".join(f"{s.tool} ({s.summary})" for s in tool_steps)
            if tool_steps
            else "I could not generate a response for that instruction."
        )

    record_activity(
        supabase,
        user_id=user_id,
        entity_type="assistant",
        action="assistant.command_executed",
        actor="smiley",
        details={
            "instruction": safe_instruction[:160],
            "tools_used": [s.tool for s in tool_steps],
            "approvals_created": approval_ids,
        },
    )

    return CommandResponseOut(
        reply=final_reply,
        steps=tool_steps,
        approval_ids=approval_ids,
        provider=last_provider,
        model=last_model,
    )

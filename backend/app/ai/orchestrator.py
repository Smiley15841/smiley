"""Smiley 2.0 Hybrid Autonomous Task Orchestrator.

Manages persistent operator tasks, dependency-ordered steps across cloud and
local Windows Desktop Agent environments, code-enforced approvals, and
resumable execution across restarts and agent disconnections.
"""

from datetime import datetime, timedelta, timezone
import hashlib
import json
from typing import Any
from supabase import Client

from app.ai.base import AIMessage, AIProvider, AIProviderNotConfiguredError
from app.ai.brain import _extract_json_object, _persist_usage
from app.ai.memory import sanitize_for_external_provider
from app.ai.policy import get_action_policy
from app.ai.tools import ToolRegistry, build_default_tool_registry
from app.core.audit import record_activity


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _hash_payload(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


async def plan_operator_task(
    *,
    provider: AIProvider,
    supabase: Client,
    user_id: str,
    instruction: str,
    execution_mode: str = "visible",
    project_id: str | None = None,
    idempotency_key: str | None = None,
    registry: ToolRegistry | None = None,
) -> dict[str, Any]:
    """Create a persistent operator task, decompose into policy-checked steps, and advance."""
    if not provider.is_configured():
        raise AIProviderNotConfiguredError(provider.status().message)

    if idempotency_key:
        existing = (
            supabase.table("operator_tasks")
            .select("*")
            .eq("idempotency_key", idempotency_key)
            .execute()
            .data
            or []
        )
        if existing:
            return get_operator_task_detail(supabase, existing[0]["id"])

    reg = registry or build_default_tool_registry()
    safe_instruction = sanitize_for_external_provider(instruction)

    task_rows = (
        supabase.table("operator_tasks")
        .insert(
            {
                "user_id": user_id,
                "project_id": project_id,
                "instruction": instruction,
                "objective": instruction[:240],
                "status": "PLANNING",
                "execution_mode": execution_mode if execution_mode in ("visible", "background") else "visible",
                "idempotency_key": idempotency_key,
            }
        )
        .execute()
        .data
        or []
    )
    if not task_rows:
        raise RuntimeError("Failed to create operator_tasks record.")
    task = task_rows[0]
    task_id = task["id"]

    # Retrieve relevant project/task context
    recent_projects = supabase.table("projects").select("id,name,status,next_action").limit(10).execute().data or []
    tool_catalog = [
        {"name": d.name, "description": d.description}
        for d in reg.definitions()
    ]
    local_actions = [
        "open_app", "open_folder", "open_vscode_project", "switch_window",
        "minimize_window", "maximize_window", "close_app", "open_url", "new_tab",
        "close_tab", "switch_tab", "list_tabs", "read_page", "fill_form",
        "capture_screen", "search_files", "read_file", "write_file",
        "organize_files", "delete_file", "run_dev_command", "input_action",
    ]

    planner_prompt = (
        "You are Smiley 2.0, a Hybrid Cloud+Local Autonomous Operator.\n"
        "Decompose the user's objective into an ordered JSON execution plan.\n"
        "Rules:\n"
        "1. Prefer cloud API tools over UI/desktop automation whenever an API exists.\n"
        "2. For local Windows operations, use tool_name='desktop_control' with arguments={'action': <local_action>, 'arguments': {...}}.\n"
        f"3. Allowed local actions: {', '.join(local_actions)}.\n"
        f"4. Available cloud tools: {json.dumps(tool_catalog)}\n"
        f"5. User projects context: {json.dumps(recent_projects)}\n"
        "Return ONLY JSON:\n"
        '{"objective": "short summary", "steps": [{"title": "step title", "tool_name": "...", "arguments": {}, "depends_on": []}]}\n'
        f"User instruction: {safe_instruction}"
    )

    resp = await provider.generate(
        [
            AIMessage(role="system", content="Return valid JSON execution plans only."),
            AIMessage(role="user", content=planner_prompt),
        ],
        temperature=0.1,
    )
    _persist_usage(supabase, user_id, "operator_plan", resp.usage)
    parsed = _extract_json_object(resp.content) or {}
    raw_steps = parsed.get("steps") if isinstance(parsed.get("steps"), list) else []

    if not raw_steps:
        raw_steps = [
            {
                "title": "Analyze objective and check workspace",
                "tool_name": "get_projects",
                "arguments": {},
                "depends_on": [],
            }
        ]

    steps_to_insert: list[dict[str, Any]] = []
    requires_task_plan_approval = False

    for idx, s in enumerate(raw_steps[:12]):
        t_name = str(s.get("tool_name") or "get_projects").strip()
        t_args = s.get("arguments") if isinstance(s.get("arguments"), dict) else {}
        policy = get_action_policy(t_name, t_args)
        if policy.requires_task_approval:
            requires_task_plan_approval = True
        steps_to_insert.append(
            {
                "user_id": user_id,
                "task_id": task_id,
                "step_index": idx,
                "title": str(s.get("title") or t_name)[:200],
                "environment": policy.environment,
                "tool_name": t_name,
                "arguments": t_args,
                "policy_category": policy.category,
                "approval_scope": policy.approval_scope,
                "status": "pending",
                "depends_on": [int(d) for d in (s.get("depends_on") or []) if isinstance(d, int) and 0 <= d < idx],
            }
        )

    supabase.table("operator_steps").insert(steps_to_insert).execute()

    objective = str(parsed.get("objective") or instruction)[:240]
    supabase.table("operator_tasks").update(
        {
            "objective": objective,
            "plan": steps_to_insert,
            "status": "AWAITING_TASK_APPROVAL" if requires_task_plan_approval else "EXECUTING",
            "updated_at": _now_iso(),
        }
    ).eq("id", task_id).execute()

    if requires_task_plan_approval:
        plan_payload = {
            "task_id": task_id,
            "objective": objective,
            "execution_mode": task["execution_mode"],
            "steps": [
                {
                    "step_index": st["step_index"],
                    "title": st["title"],
                    "tool_name": st["tool_name"],
                    "environment": st["environment"],
                    "approval_scope": st["approval_scope"],
                }
                for st in steps_to_insert
            ],
        }
        supabase.table("approvals").insert(
            {
                "user_id": user_id,
                "task_id": task_id,
                "approval_scope": "task",
                "action_type": "task_plan",
                "target_service": "smiley_operator",
                "title": f"Authorize plan: {objective[:100]}",
                "description": f"Task-level approval for {len(steps_to_insert)} planned step(s) in {task['execution_mode']} mode.",
                "consequences": "Authorizes non-sensitive cloud and local steps in this plan. Sensitive actions still require individual approval.",
                "payload": plan_payload,
                "payload_hash": _hash_payload(plan_payload),
                "expires_at": (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat(),
                "requested_by": "smiley",
            }
        ).execute()
        record_activity(
            supabase,
            user_id=user_id,
            entity_type="operator_task",
            entity_id=task_id,
            action="operator.awaiting_task_approval",
            actor="smiley",
            details={"objective": objective, "steps_count": len(steps_to_insert)},
        )
        return get_operator_task_detail(supabase, task_id)

    return await advance_operator_task(supabase=supabase, user_id=user_id, task_id=task_id, registry=reg)


async def advance_operator_task(
    *,
    supabase: Client,
    user_id: str,
    task_id: str,
    registry: ToolRegistry | None = None,
) -> dict[str, Any]:
    """Advance an operator task through ready cloud/local steps until blocked, waiting, or complete."""
    tasks = supabase.table("operator_tasks").select("*").eq("id", task_id).execute().data or []
    if not tasks:
        raise ValueError("Operator task not found.")
    task = tasks[0]
    if task["status"] in ("PAUSED", "CANCELLED", "COMPLETED", "FAILED"):
        return get_operator_task_detail(supabase, task_id)

    reg = registry or build_default_tool_registry()
    steps = (
        supabase.table("operator_steps")
        .select("*")
        .eq("task_id", task_id)
        .order("step_index")
        .execute()
        .data
        or []
    )

    supabase.table("operator_tasks").update({"status": "EXECUTING", "updated_at": _now_iso()}).eq("id", task_id).execute()

    by_idx = {int(s["step_index"]): s for s in steps}

    for step in steps:
        if step["status"] in ("completed", "skipped"):
            continue
        if step["status"] == "waiting_local":
            supabase.table("operator_tasks").update(
                {"status": "WAITING_FOR_LOCAL_AGENT", "updated_at": _now_iso()}
            ).eq("id", task_id).execute()
            return get_operator_task_detail(supabase, task_id)
        if step["status"] == "awaiting_approval":
            supabase.table("operator_tasks").update(
                {"status": "AWAITING_ACTION_APPROVAL", "updated_at": _now_iso()}
            ).eq("id", task_id).execute()
            return get_operator_task_detail(supabase, task_id)
        if step["status"] == "failed":
            supabase.table("operator_tasks").update(
                {
                    "status": "FAILED",
                    "error_message": step.get("error_message") or "Step failed.",
                    "updated_at": _now_iso(),
                }
            ).eq("id", task_id).execute()
            return get_operator_task_detail(supabase, task_id)

        deps = step.get("depends_on") or []
        if any(by_idx.get(d, {}).get("status") != "completed" for d in deps):
            continue

        policy = get_action_policy(step["tool_name"], step.get("arguments") or {})

        # Enforce individual approval before executing sensitive actions
        if policy.requires_individual_approval and not step.get("approval_id"):
            if step["environment"] == "cloud":
                # PREPARE tools (draft_email_reply, draft_whatsapp, propose_calendar_event) create an approval record
                res = await reg.execute(step["tool_name"], supabase, user_id, step.get("arguments") or {})
                step_updates: dict[str, Any] = {
                    "result": res.data if isinstance(res.data, dict) else {"output": res.data},
                    "verified": res.ok,
                    "started_at": _now_iso(),
                }
                if res.approval_id:
                    step_updates["approval_id"] = res.approval_id
                    step_updates["status"] = "awaiting_approval"
                    supabase.table("approvals").update(
                        {
                            "task_id": task_id,
                            "step_id": step["id"],
                            "approval_scope": "action",
                            "target_service": policy.target_service,
                            "consequences": policy.consequences,
                            "expires_at": (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat(),
                        }
                    ).eq("id", res.approval_id).execute()
                    supabase.table("operator_steps").update(step_updates).eq("id", step["id"]).execute()
                    supabase.table("operator_tasks").update(
                        {"status": "AWAITING_ACTION_APPROVAL", "updated_at": _now_iso()}
                    ).eq("id", task_id).execute()
                    return get_operator_task_detail(supabase, task_id)
                else:
                    step_updates["status"] = "completed" if res.ok else "failed"
                    step_updates["error_message"] = None if res.ok else res.summary
                    step_updates["completed_at"] = _now_iso()
                    supabase.table("operator_steps").update(step_updates).eq("id", step["id"]).execute()
                    step["status"] = step_updates["status"]
                    continue
            else:
                # Sensitive local action (delete_file, close_app, fill_form, git_push_or_deploy)
                apr_payload = {
                    "task_id": task_id,
                    "step_id": step["id"],
                    "tool_name": step["tool_name"],
                    "arguments": step.get("arguments") or {},
                }
                apr_rows = (
                    supabase.table("approvals")
                    .insert(
                        {
                            "user_id": user_id,
                            "task_id": task_id,
                            "step_id": step["id"],
                            "approval_scope": "action",
                            "action_type": "desktop_action",
                            "target_service": policy.target_service,
                            "title": f"Authorize local action: {step['title']}",
                            "description": policy.consequences,
                            "consequences": policy.consequences,
                            "payload": apr_payload,
                            "payload_hash": _hash_payload(apr_payload),
                            "expires_at": (datetime.now(timezone.utc) + timedelta(hours=12)).isoformat(),
                            "requested_by": "smiley",
                        }
                    )
                    .execute()
                    .data
                    or []
                )
                apr_id = apr_rows[0]["id"] if apr_rows else None
                supabase.table("operator_steps").update(
                    {"status": "awaiting_approval", "approval_id": apr_id}
                ).eq("id", step["id"]).execute()
                supabase.table("operator_tasks").update(
                    {"status": "AWAITING_ACTION_APPROVAL", "updated_at": _now_iso()}
                ).eq("id", task_id).execute()
                return get_operator_task_detail(supabase, task_id)

        # Dispatch local step to Windows Desktop Agent
        if step["environment"] == "local":
            agents = (
                supabase.table("desktop_agents")
                .select("id,device_name,status,last_seen_at,paused")
                .order("created_at", desc=True)
                .limit(1)
                .execute()
                .data
                or []
            )
            if not agents:
                supabase.table("operator_steps").update(
                    {"status": "waiting_local", "error_message": "No paired Windows Desktop Agent."}
                ).eq("id", step["id"]).execute()
                supabase.table("operator_tasks").update(
                    {"status": "WAITING_FOR_LOCAL_AGENT", "updated_at": _now_iso()}
                ).eq("id", task_id).execute()
                return get_operator_task_detail(supabase, task_id)

            agent = agents[0]
            cmd_args = (step.get("arguments") or {}).get("arguments")
            if not isinstance(cmd_args, dict):
                cmd_args = step.get("arguments") or {}
            local_tool = str((step.get("arguments") or {}).get("action") or step["tool_name"].replace("desktop:", ""))

            cmd_rows = (
                supabase.table("desktop_commands")
                .insert(
                    {
                        "user_id": user_id,
                        "agent_id": agent["id"],
                        "task_id": task_id,
                        "step_id": step["id"],
                        "tool_name": local_tool,
                        "arguments": cmd_args,
                        "execution_mode": task.get("execution_mode", "visible"),
                        "idempotency_key": f"{task_id}:{step['id']}",
                        "status": "pending",
                    }
                )
                .execute()
                .data
                or []
            )
            cmd_id = cmd_rows[0]["id"] if cmd_rows else None
            supabase.table("operator_steps").update(
                {"status": "waiting_local", "desktop_command_id": cmd_id, "started_at": _now_iso()}
            ).eq("id", step["id"]).execute()
            supabase.table("operator_tasks").update(
                {"status": "WAITING_FOR_LOCAL_AGENT", "updated_at": _now_iso()}
            ).eq("id", task_id).execute()
            return get_operator_task_detail(supabase, task_id)

        # Execute cloud READ/PREPARE step
        res = await reg.execute(step["tool_name"], supabase, user_id, step.get("arguments") or {})
        step_status = "completed" if res.ok else "failed"
        supabase.table("operator_steps").update(
            {
                "status": step_status,
                "result": res.data if isinstance(res.data, dict) else {"summary": res.summary, "items": res.data},
                "error_message": None if res.ok else res.summary,
                "verified": res.ok,
                "started_at": _now_iso(),
                "completed_at": _now_iso(),
            }
        ).eq("id", step["id"]).execute()
        step["status"] = step_status
        if not res.ok:
            supabase.table("operator_tasks").update(
                {"status": "FAILED", "error_message": res.summary, "updated_at": _now_iso()}
            ).eq("id", task_id).execute()
            return get_operator_task_detail(supabase, task_id)

    # Verification & final report
    refreshed_steps = (
        supabase.table("operator_steps")
        .select("*")
        .eq("task_id", task_id)
        .order("step_index")
        .execute()
        .data
        or []
    )
    all_done = all(s["status"] in ("completed", "skipped") for s in refreshed_steps)
    if all_done:
        summary_lines = [
            f"- {s['title']} [{s['environment']}]: {s['status']}"
            for s in refreshed_steps
        ]
        report = f"Completed objective: {task.get('objective')}\n" + "\n".join(summary_lines)
        supabase.table("operator_tasks").update(
            {
                "status": "COMPLETED",
                "final_report": report,
                "completed_at": _now_iso(),
                "updated_at": _now_iso(),
            }
        ).eq("id", task_id).execute()
        record_activity(
            supabase,
            user_id=user_id,
            entity_type="operator_task",
            entity_id=task_id,
            action="operator.task_completed",
            actor="smiley",
            details={"objective": task.get("objective")},
        )
    return get_operator_task_detail(supabase, task_id)


def get_operator_task_detail(supabase: Client, task_id: str) -> dict[str, Any]:
    tasks = supabase.table("operator_tasks").select("*").eq("id", task_id).execute().data or []
    if not tasks:
        raise ValueError("Operator task not found.")
    steps = (
        supabase.table("operator_steps")
        .select("*")
        .eq("task_id", task_id)
        .order("step_index")
        .execute()
        .data
        or []
    )
    approvals = (
        supabase.table("approvals")
        .select("*")
        .eq("task_id", task_id)
        .order("created_at", desc=True)
        .execute()
        .data
        or []
    )
    return {**tasks[0], "steps": steps, "approvals": approvals}

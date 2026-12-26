# Smiley 2.0 — Hybrid Autonomous Personal AI Operator Architecture & Plan

## 1. Existing Architecture Diagram

```
+-----------------------+        HTTPS / JWT        +----------------------------------+
|   React + Vite UI     | ------------------------> |      FastAPI Backend (Render)    |
|  CommandCentre.tsx    |                           |  commander.py (4-step loop)      |
|  TutorPage.tsx        |                           |  tools.py (ToolRegistry)         |
|  ApprovalsPage.tsx    |                           |  approvals.py / drive_tutor.py   |
|  SettingsPage.tsx     |                           |  desktop.py (command queue)      |
+-----------------------+                           +----------------+-----------------+
           |                                                         |
           | Supabase Auth (JWT)                                     | User-scoped RLS / HTTPS
           v                                                         v
+-----------------------+                           +----------------------------------+
|   Supabase Postgres   | <------------------------ |   External Cloud APIs            |
|  projects, tasks,     |                           |  Gemini (AI), Gmail, Calendar,   |
|  approvals, messages, |                           |  Drive (metadata-only bug),      |
|  drive_*, tutor_*,    |                           |  GitHub, WhatsApp Cloud API      |
|  desktop_agents/cmds  |                           +----------------------------------+
+-----------------------+
           ^
           | Outbound Poll (3s heartbeat) + JWT + X-Agent-Token
+-----------------------+
| Windows Desktop Agent |
| desktop_agent/agent.py|
| Playwright + pywinauto|
+-----------------------+
```

## 2. Working-Feature Inventory
- **Auth & RLS**: Supabase Auth JWT validation (`backend/app/core/auth.py`), user-scoped PostgREST queries, RLS on all tables.
- **Projects, Tasks, Reminders, Activity**: Full CRUD (`projects.py`, `tasks.py`, `automation.py`, `activity.py`) and audit logging (`audit.py`).
- **AI Provider Abstraction**: Interchangeable Gemini Free Tier + optional Ollama (`factory.py`, `providers/gemini.py`, `providers/ollama.py`), PII redaction (`memory.py`), token usage logging.
- **Gmail, Calendar, GitHub, WhatsApp**: Multi-account Google OAuth (`integrations.py`), Gmail incremental/full sync & reply drafting (`communications.py`, `google_api.py`), Calendar sync & conflict detection (`schedule.py`), GitHub repo/issue/PR inspection & WhatsApp webhook/drafting (`expanded_integrations.py`).
- **Approval-Gated Execution**: `approvals.py` with SHA-256 `payload_hash` integrity check for `send_email`, `calendar_event`, `send_whatsapp`, and `create_drive_doc`.
- **Desktop Pairing & Heartbeat**: Agent pairing (`POST /api/v1/desktop/pair`), token hashing (`SHA-256`), heartbeat polling, and `cancel-all` kill switch (`desktop.py`, `desktop_agent/agent.py`).
- **Analytics & Flutter Mobile**: Productivity analytics + schedule optimizer (`analytics.py`), Flutter companion shell (`mobile/lib/main.dart`).

## 3. Broken-Feature Inventory
1. **Google Drive Indexing & Creation (403 Root Cause)**: `backend/app/integrations/google_oauth.py` (`SERVICE_SCOPES["drive"]`) only requests `drive.metadata.readonly`, so downloading/exporting files (`drive_tutor.py` / `google_drive.py`) and creating Google Docs fails with HTTP 403 on real Google accounts.
2. **PDF & XLSX Extraction**: `google_drive.py` uses a raw UTF-8 decode fallback for PDFs (producing garbled binary bytes on compressed PDFs) and lacks XLSX sheet/cell extraction.
3. **Desktop Tool Coordination**: `_tool_desktop_control` in `tools.py` queues a row in `desktop_commands` and returns immediately without tracking execution completion, preventing multi-step hybrid cloud+local workflows.
4. **Screenshot Payload**: `capture_screen` in `desktop_agent/agent.py` truncates the base64 image to 120 characters (`b64[:120] + "..."`), making screen awareness unusable.

## 4. Missing-Feature Inventory
1. **Persistent Operator Task & State Machine**: No `operator_tasks` / `operator_steps` tables; no lifecycle states (`RECEIVED`, `UNDERSTANDING`, `PLANNING`, `PREPARING`, `AWAITING_TASK_APPROVAL`, `EXECUTING`, `AWAITING_ACTION_APPROVAL`, `VERIFYING`, `COMPLETED`, `PAUSED`, `FAILED`, `CANCELLED`, `WAITING_FOR_LOCAL_AGENT`, `WAITING_FOR_USER`); no recovery across refresh/restart/agent disconnect; no idempotency keys.
2. **Action-Policy Registry & Hybrid Approvals**: No code-enforced policy registry separating `READ`, `PREPARE`, `EXECUTE`, task-level approval vs mandatory individual sensitive-action approval, expiration, or scope enforcement.
3. **Complete Windows Desktop Agent**: Missing `visible` vs `background` mode control, local file subsystem (search/read/create/edit/move/copy/rename/diff), VS Code project launching, allowlisted dev command runner (`pytest`, `npm`, `git status/diff`), browser DOM interaction (read content, fill forms, click), and mouse/keyboard/scroll actions.
4. **Hybrid Cloud + Local Coordination**: No mechanism for a single `operator_task` to execute cloud steps, dispatch local steps to the Windows agent, pause in `WAITING_FOR_LOCAL_AGENT` if offline, resume on agent callback, verify outcomes, and produce one consolidated report.
5. **Drive Folder Browsing & Sync Health**: No folder hierarchy browsing, folder-level batch indexing, per-file error reporting, or deleted-file detection.
6. **Project/Task Continuity Memory**: No `"Continue where we stopped with X"` retrieval over persisted operator tasks, decisions, and blockers.

## 5. Proposed Smiley 2.0 Architecture

```
+-----------------------------------------------------------------------+
|                Command Centre UI (Text + Voice + Approvals)           |
|  - Live Task Lifecycle, Step Plan, Execution Mode (Visible/Background)|
|  - Task-Level Plan Approval + Individual Sensitive-Action Approvals   |
+-----------------------------------+-----------------------------------+
                                    | REST + Polling / SSE-ready state
                                    v
+-----------------------------------------------------------------------+
|                 FastAPI Operator Core (Cloud Brain)                   |
|  1. Policy Engine (app/ai/policy.py) — Code-enforced READ/PREPARE/    |
|     EXECUTE, task_approval vs individual_approval, risk & reversibility|
|  2. Task Orchestrator (app/ai/orchestrator.py) — Persistent DAG/steps,|
|     state machine, idempotency keys, cloud/local dispatch, recovery   |
|  3. Hybrid Tool Registry (app/ai/tools.py) — API-first cloud tools +  |
|     local desktop/file/dev/browser dispatchers                        |
|  4. Verification & Context Engine — Outcome checks + project recall   |
+-------------------+-------------------------------+-------------------+
                    |                               |
                    v                               v
+-----------------------------------+   +-------------------------------+
|      Supabase PostgreSQL (RLS)    |   |   Windows Desktop Agent       |
|  operator_tasks, operator_steps,  |   |   (desktop_agent/agent.py)    |
|  approvals (task_id, scope, exp), |   |  - Visible / Background mode  |
|  desktop_agents, desktop_commands,|   |  - File & Diff Subsystem      |
|  drive_documents, drive_chunks    |   |  - Allowlisted Dev Runner     |
+-----------------------------------+   |  - Playwright DOM & Tabs      |
                                        |  - pywinauto UI + Mouse/Keys  |
                                        +-------------------------------+
```

## 6. Database Changes Required
New migration `supabase/migrations/202612260001_smiley_2_0_operator.sql` (all RLS-protected with `auth.uid() = user_id`):
1. `operator_tasks`: `id`, `user_id`, `project_id`, `instruction`, `objective`, `status` (all 14 lifecycle states), `execution_mode` (`visible` | `background`), `plan` (jsonb), `context_snapshot` (jsonb), `final_report`, `error_message`, `idempotency_key` (unique per user), `created_at`, `updated_at`, `completed_at`.
2. `operator_steps`: `id`, `user_id`, `task_id` (FK), `step_index`, `title`, `environment` (`cloud` | `local`), `tool_name`, `arguments` (jsonb), `policy_category` (`READ` | `PREPARE` | `EXECUTE`), `approval_scope` (`none` | `task` | `individual`), `status` (`pending` | `awaiting_approval` | `waiting_local` | `running` | `completed` | `failed` | `skipped` | `cancelled`), `depends_on` (integer[]), `approval_id` (FK), `desktop_command_id` (FK), `result` (jsonb), `error_message`, `verified` (boolean), `started_at`, `completed_at`.
3. Alter `approvals`: add `task_id`, `step_id`, `approval_scope` (`action` | `task`), `target_service`, `consequences`, `expires_at`.
4. Alter `desktop_agents`: add `execution_mode` (`visible` | `background`), `paused` (boolean), `allowed_roots` (text[]).
5. Alter `desktop_commands`: add `task_id`, `step_id`, `execution_mode`, `idempotency_key`.
6. Alter `drive_documents`: add `folder_id`, `status` (`indexed` | `error` | `deleted`), `error_message`.

## 7. Implementation Plan (Phases 2–10)
- **Phase 2 (Core Orchestrator)**: Implement `operator_tasks` & `operator_steps` state machine, planner, idempotency, recovery, and project-continuity memory.
- **Phase 3 (Unified Approval & Policy Engine)**: Implement `app/ai/policy.py` action-policy registry, task-level + individual approvals with expiration, and policy enforcement in orchestrator & `approvals.py`.
- **Phase 4 (Windows Desktop Agent)**: Upgrade `desktop_agent/agent.py` with visible/background mode, local file subsystem (search/read/create/edit/move/copy/rename/diff), VS Code & allowlisted dev commands, Playwright DOM interaction, and UIA mouse/keyboard/screenshot.
- **Phase 5 (Hybrid Coordination)**: Wire `operator_steps` <-> `desktop_commands` so cloud tasks wait in `WAITING_FOR_LOCAL_AGENT`, resume on agent result callback, verify outcomes, and continue subsequent cloud/AI steps.
- **Phase 6 (Google Drive & Tutor)**: Fix OAuth scopes (`drive.readonly` + `drive.file`), add `pypdf` & `openpyxl` extraction, folder browsing, batch indexing with per-file error reporting, and deleted-file detection.
- **Phase 7 (Unified Service Integrations)**: Ensure Gmail, Drive, Calendar, GitHub, and WhatsApp tools are policy-tagged and wired into the orchestrator.
- **Phase 8 (Command Centre & Monitoring UI)**: Upgrade `CommandCentre.tsx`, `ApprovalsPage.tsx`, `TutorPage.tsx`, and `SettingsPage.tsx` with live task lifecycle, plan review, visible/background toggle, pause/resume/stop, and indexing status.
- **Phase 9 (Testing & Acceptance Verification)**: Run automated backend tests covering all 8 acceptance scenarios + frontend typecheck/build + live verification checks.
- **Phase 10 (Deployment)**: Verify `render.yaml`, Vercel config, env vars, and migration instructions.

## 8. Dependencies & Cost Implications
- **Added Python packages (Free / Open-source)**: `pypdf` (PDF text & page extraction) and `openpyxl` (XLSX sheet/cell extraction) in `backend/requirements.txt`.
- **Existing packages**: `playwright`, `pywinauto`, `pywin32`, `pillow`, `httpx` already installed in `desktop_agent/.venv`.
- **Cost**: \$0 recurring cost (Gemini Free Tier + optional Ollama + Supabase/Render/Vercel free tiers).

## 9. Security Risks & Mitigations
- **Arbitrary command/file access**: Mitigated by strict `ALLOWED_DESKTOP_TOOLS`, allowlisted `WHITELISTED_APPS` and `ALLOWED_DEV_COMMANDS` (no `shell=True`), and `allowed_roots` path-traversal checks on all file operations.
- **Approval bypass via mode/tool switching**: Mitigated by code-enforced `ActionPolicyRegistry` in `app/ai/policy.py` — LLM cannot override `requires_individual_approval` or `payload_hash` verification.
- **Token/secret leakage**: OAuth tokens and agent tokens remain server-side (`token_hash` only in DB); external AI prompts pass through `sanitize_for_external_provider`.
- **Stale/replayed approvals**: Mitigated by `payload_hash`, `expires_at`, and single-use status transitions (`pending` -> `approved`/`rejected`).

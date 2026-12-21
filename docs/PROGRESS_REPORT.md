# Smiley — Development Audit & Progress Report

**Date:** 2026-11-30  
**Repository:** `C:\Users\SKYLAND\.gemini\antigravity\scratch\smiley`

---

## 1. Project Overview

Smiley is an approval-based Personal AI Assistant / Chief of Staff platform built with a React + TypeScript + Vite + Tailwind CSS frontend, a Python + FastAPI backend, and Supabase (PostgreSQL, Auth, Row Level Security). It uses a **free-first, interchangeable AI provider architecture** (Google Gemini Free Tier or optional local Ollama, defaulting to unconfigured `none` with zero paid dependencies).

---

## 2. Actual Repository Structure

```text
smiley/
├── .gitignore
├── README.md
├── docs/
│   ├── AI_ARCHITECTURE.md
│   ├── MILESTONES.md
│   └── PROGRESS_REPORT.md
├── supabase/
│   └── migrations/
│       └── 202611300001_initial_schema.sql
├── backend/
│   ├── .env                          # Local secrets (gitignored)
│   ├── .env.example
│   ├── pytest.ini
│   ├── requirements.txt
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py
│   │   ├── ai/
│   │   │   ├── __init__.py
│   │   │   ├── base.py
│   │   │   ├── factory.py
│   │   │   ├── memory.py
│   │   │   ├── usage.py
│   │   │   └── providers/
│   │   │       ├── __init__.py
│   │   │       ├── gemini.py
│   │   │       ├── ollama.py
│   │   │       └── unconfigured.py
│   │   ├── api/
│   │   │   ├── __init__.py
│   │   │   └── routes/
│   │   │       ├── __init__.py
│   │   │       ├── ai.py
│   │   │       ├── auth.py
│   │   │       └── health.py
│   │   ├── core/
│   │   │   ├── __init__.py
│   │   │   ├── auth.py
│   │   │   ├── config.py
│   │   │   └── supabase.py
│   │   └── schemas/
│   │       ├── __init__.py
│   │       └── common.py
│   └── tests/
│       ├── __init__.py
│       ├── test_ai_provider.py
│       └── test_health.py
└── frontend/
    ├── .env                          # Local config (gitignored)
    ├── .env.example
    ├── index.html
    ├── package.json
    ├── package-lock.json
    ├── postcss.config.js
    ├── tailwind.config.ts
    ├── tsconfig.json
    ├── vite.config.ts
    └── src/
        ├── App.tsx
        ├── index.css
        ├── main.tsx
        ├── vite-env.d.ts
        ├── components/
        │   ├── layout/
        │   │   ├── AppShell.tsx
        │   │   └── SmileyMark.tsx
        │   └── ui/
        │       ├── PageHeader.tsx
        │       └── PreviewTag.tsx
        ├── context/
        │   └── AuthContext.tsx
        ├── lib/
        │   ├── api.ts
        │   └── supabase.ts
        └── pages/
            ├── ActivityPage.tsx
            ├── ApprovalsPage.tsx
            ├── AuthPage.tsx
            ├── CommunicationsPage.tsx
            ├── OverviewPage.tsx
            ├── ProjectsPage.tsx
            ├── SchedulePage.tsx
            ├── SettingsPage.tsx
            └── TasksPage.tsx
```

**Git state:** Repository is initialized on branch `master`, with **0 commits** so far (all non-ignored files are untracked `??`).

---

## 3. Feature Classification

### Complete and Verified
- **Repository & Environment Setup:** Python `3.12.10` (`backend/.venv`), Node `v26.2.0`, npm `11.13.0`, Git `2.54.0`.  
  *Files:* `.gitignore`, `README.md`, `docs/MILESTONES.md`.
- **Database Schema & RLS Migration:** Applied in Supabase SQL Editor (`Success. No rows returned.`) for all 8 initial entities (`projects`, `milestones`, `tasks`, `contacts`, `commitments`, `approvals`, `activity_logs`, `daily_logs`) with `auth.uid() = user_id` RLS policies and `updated_at` triggers.  
  *Files:* `supabase/migrations/202611300001_initial_schema.sql`.
- **Backend Health & Auth Guard (`GET /health`, `GET /api/v1/me`):** Verified via `tests/test_health.py` (`3 passed in 6.03s`).  
  *Files:* `backend/app/main.py`, `backend/app/api/routes/health.py`, `backend/app/api/routes/auth.py`, `backend/app/core/auth.py`, `backend/tests/test_health.py`.
- **Free-First AI Provider Abstraction & Status Endpoint (`GET /api/v1/ai/status`):** `UnconfiguredProvider`, `GeminiFreeProvider`, `OllamaProvider`, `get_ai_provider`, PII redaction (`sanitize_for_external_provider`), and status endpoint verified via `tests/test_ai_provider.py` (`6 passed in 5.18s`).  
  *Files:* `backend/app/ai/*`, `backend/app/api/routes/ai.py`, `backend/tests/test_ai_provider.py`, `docs/AI_ARCHITECTURE.md`.
- **Frontend TypeScript & Vite Production Build:** `npm run build` (`tsc -b && vite build`) passed with 0 errors (`27.47s`).  
  *Files:* `frontend/package.json`, `frontend/tsconfig.json`, `frontend/vite.config.ts`, `frontend/tailwind.config.ts`, `frontend/src/vite-env.d.ts`.

### Implemented but Not Verified (Runtime / Live Integration)
- **Live Supabase JWT Verification in FastAPI:** `get_current_user` calls `client.auth.get_user(token)` and attaches the token to `client.postgrest.auth(token)`; unit-tested with a mocked user dependency, not yet tested with a real Supabase JWT against the live project.  
  *Files:* `backend/app/core/auth.py`, `backend/app/core/supabase.py`.
- **Live AI Text/Tool Generation (`GeminiFreeProvider.generate`, `OllamaProvider.generate`):** Implemented using `httpx`, not yet called against live Gemini or Ollama endpoints (intentionally deferred until user approves API usage).  
  *Files:* `backend/app/ai/providers/gemini.py`, `backend/app/ai/providers/ollama.py`.
- **TokenUsageTracker & MemoryRetriever:** In-memory `TokenUsageTracker` and `MemoryRetriever` protocol / `MemoryRecord` contract exist, not yet persisted to Supabase.  
  *Files:* `backend/app/ai/usage.py`, `backend/app/ai/memory.py`.
- **Frontend Auth Flow, App Shell & Settings Connectivity:** `AuthPage`, `AuthContext`, `AppShell` (desktop rail + mobile drawer), and `SettingsPage` (`/health` + `/api/v1/ai/status` queries) compile cleanly, not yet verified interactively in a running browser.  
  *Files:* `frontend/src/context/AuthContext.tsx`, `frontend/src/pages/AuthPage.tsx`, `frontend/src/components/layout/AppShell.tsx`, `frontend/src/pages/SettingsPage.tsx`.

### Partially Implemented
- **Frontend Pages (7 of 8 routes):** `OverviewPage`, `ProjectsPage`, `TasksPage`, `SchedulePage`, `CommunicationsPage`, `ApprovalsPage`, and `ActivityPage` currently render `PageHeader` shells only without page content, forms, or data wiring.  
  *Files:* `frontend/src/pages/*.tsx`.
- **Approvals Navigation Badge:** `AppShell.tsx` currently displays a hardcoded `badgeCount: 2` on the `Approvals` nav item instead of reading live or shared state.  
  *File:* `frontend/src/components/layout/AppShell.tsx`.

### Planned but Not Started
- **Backend CRUD APIs** for `projects`, `milestones`, `tasks`, `contacts`, `commitments`, `approvals`, `activity_logs`, and `daily_logs`.
- **RAG & Persistent AI Memory Table (`ai_memories`)** and automated daily briefings (**M2**).
- **Gmail OAuth & Google Calendar Integration** (**M3**).
- **Scheduled Reminders & Background Jobs** (**M4**).
- **Cloud Deployment** on Render (backend) and Vercel (frontend) (**M1.7**).

### Blocked
- **Running `asyncio`-based `pytest` inside the network-isolated Windows sandbox:** Python's `asyncio.new_event_loop()` on Windows calls `_make_self_pipe()` → `socket.socketpair()` → `accept()`, which hangs in the sandbox. Workaround: run targeted `pytest` commands with loopback socket access (`BypassSandbox: true`, or in a normal local PowerShell terminal).

---

## 4. Testing & `TestClient` Fix Status

- **Previous `TestClient` issue:** `fastapi.testclient.TestClient` (`starlette 1.10.0` + `httpx 0.28.1`) emitted `StarletteDeprecationWarning` and hung indefinitely on `anyio`'s `BlockingPortal`.
- **Fix status:** **Applied and verified** in both `backend/tests/test_health.py` and `backend/tests/test_ai_provider.py` using `httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")` wrapped in `asyncio.wait_for(..., timeout=5.0)`.
- **Targeted test results:**
  - `tests/test_health.py`: **3 passed in 6.03s**
  - `tests/test_ai_provider.py`: **6 passed in 5.18s**

---

## 5. Frontend Design Audit

- **Visual Identity:** *Paper, Ink & Forest* (`#F7F6F2` warm paper, `#FFFFFF` surfaces, `#EFEDE7` stone, `#141514` ink, `#1B4332` forest emerald, `#B45309` ochre, `#991B1B` crimson) paired with `Newsreader` (serif headings), `Inter` (UI/body), and `JetBrains Mono` (metadata). Clean, calm, editorial — zero purple AI gradients, zero glassmorphism, zero emoji nav.
- **Navigation & Component Architecture:** `AppShell` provides a `228px` sticky desktop rail + mobile/tablet slide-over drawer (`Escape` + backdrop close) with all 8 routes (`Overview`, `Projects`, `Tasks`, `Schedule`, `Communications`, `Approvals`, `Activity`, `Settings`). Reusable primitives (`SmileyMark`, `PageHeader`, `PreviewTag`) are in place.
- **Responsive Behaviour:** Desktop left rail switches to a top header + slide-over drawer below `lg` (`1024px`).
- **Missing Functionality & Design Weaknesses:**
  - 7 of 8 pages are still header-only shells.
  - `Approvals` nav badge (`2`) is hardcoded in `AppShell.tsx` and needs to reflect actual pending approvals state.
  - `vite build` reports a `558.65 kB` main JS chunk (can be code-split with `React.lazy` later if desired).

---

## 6. Architecture Audit

- **React + TypeScript + Vite + Tailwind + TanStack Query + React Router + Lucide:** Correctly configured, zero unnecessary UI frameworks.
- **FastAPI + Pydantic + Supabase Python Client:** Modular `core/`, `api/routes/`, `schemas/`, `ai/` layout.
- **Supabase PostgreSQL, Auth & RLS:** 8 tables deployed with RLS enabled; backend uses user-scoped JWT (`client.postgrest.auth(token)`) for defense-in-depth.
- **Interchangeable Free-First AI Providers:** `AIProvider` ABC supports `UnconfiguredProvider`, `GeminiFreeProvider`, and `OllamaProvider` via env vars with zero paid AI dependencies.
- **RAG, Memory & Approval-Controlled Actions:** `MemoryRetriever` + `sanitize_for_external_provider()` + `TokenUsageTracker` contracts exist; `approvals` and `activity_logs` tables are ready in Postgres; backend execution/approval endpoints are not yet built.

---

## 7. Known Bugs & Security Risks

- **Known Bugs:**
  1. Hardcoded `badgeCount: 2` on `Approvals` in `AppShell.tsx`.
  2. `asyncio`-based `pytest` hangs inside network-isolated Windows sandbox due to `socketpair()` in `ProactorEventLoop._make_self_pipe()`.
- **Security Risks:**
  1. **No initial Git commit yet** — ensure `.env` files remain untracked/ignored before the first `git commit`.
  2. **CORS origins** default to `http://localhost:5173` — must be updated to the deployed Vercel domain before cloud deployment.
  3. **Live PII redaction** (`sanitize_for_external_provider`) is implemented as a helper but not yet enforced in an orchestration pipeline (since M2 AI generation endpoints are not built yet).

---

## 8. Milestones & Immediate Next 3 Tasks

- **Current Milestone:** **M1 — Foundation** (`M1.1`–`M1.5` complete; `M1.6` core pages/CRUD and `M1.7` cloud deployment remaining).
- **Remaining Milestones:** **M2** (AI Brain & RAG), **M3** (Email & Calendar), **M4** (Automation), **M5** (Expanded Integrations), **M6** (Advanced Assistant & Flutter).

### Immediate Next 3 Tasks
1. **Build Stage 4 (`OverviewPage`):** Implement the full editorial Command Centre dashboard (Daily Briefing, Today's Focus + Recommended Next Action, Project Intelligence, Communications alerts, Schedule & Commitments, and interactive Approvals with explicit `Preview data` badges where backend endpoints are pending) and remove the hardcoded badge in `AppShell.tsx`.
2. **Build Stage 5 (Remaining 7 Pages):** Implement `Projects`, `Tasks`, `Schedule`, `Communications`, `Approvals`, `Activity`, and `Settings` with validated forms and loading/empty/error states.
3. **Implement M1 Backend CRUD Endpoints:** Add FastAPI routes for `projects`, `milestones`, `tasks`, `approvals`, and `activity_logs` backed by Supabase RLS, and connect the frontend to live database records.

---

## 9. Commands to Run Frontend & Backend

### Backend (FastAPI)
```powershell
cd C:\Users\SKYLAND\.gemini\antigravity\scratch\smiley\backend
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

### Backend Targeted Tests
```powershell
cd C:\Users\SKYLAND\.gemini\antigravity\scratch\smiley\backend
.\.venv\Scripts\pytest.exe tests\test_health.py -v
.\.venv\Scripts\pytest.exe tests\test_ai_provider.py -v
```

### Frontend (Vite Dev Server & Build)
```powershell
cd C:\Users\SKYLAND\.gemini\antigravity\scratch\smiley\frontend
npm run dev
npm run build
```

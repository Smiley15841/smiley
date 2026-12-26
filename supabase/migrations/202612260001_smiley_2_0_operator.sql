-- Smiley 2.0: Hybrid Autonomous Personal AI Operator
-- Persistent Operator Tasks, Steps, Policy-enforced Approvals, Desktop Modes, and Drive Sync Health.
-- All tables protected by Row Level Security (auth.uid() = user_id).

CREATE TABLE IF NOT EXISTS public.operator_tasks (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
  project_id uuid REFERENCES public.projects(id) ON DELETE SET NULL,
  instruction text NOT NULL,
  objective text NOT NULL DEFAULT '',
  status text NOT NULL DEFAULT 'RECEIVED' CHECK (
    status IN (
      'RECEIVED', 'UNDERSTANDING', 'PLANNING', 'PREPARING',
      'AWAITING_TASK_APPROVAL', 'EXECUTING', 'AWAITING_ACTION_APPROVAL',
      'VERIFYING', 'COMPLETED', 'FAILED', 'PAUSED', 'CANCELLED',
      'PARTIALLY_COMPLETED', 'WAITING_FOR_LOCAL_AGENT', 'WAITING_FOR_USER'
    )
  ),
  execution_mode text NOT NULL DEFAULT 'visible' CHECK (execution_mode IN ('visible', 'background')),
  plan jsonb NOT NULL DEFAULT '[]'::jsonb,
  context_snapshot jsonb NOT NULL DEFAULT '{}'::jsonb,
  final_report text,
  error_message text,
  idempotency_key text,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  completed_at timestamptz,
  UNIQUE (user_id, idempotency_key)
);

CREATE INDEX IF NOT EXISTS idx_operator_tasks_user_status
  ON public.operator_tasks (user_id, status, created_at DESC);

ALTER TABLE public.operator_tasks ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "operator_tasks_select_own" ON public.operator_tasks;
CREATE POLICY "operator_tasks_select_own" ON public.operator_tasks
  FOR SELECT USING (auth.uid() = user_id);
DROP POLICY IF EXISTS "operator_tasks_insert_own" ON public.operator_tasks;
CREATE POLICY "operator_tasks_insert_own" ON public.operator_tasks
  FOR INSERT WITH CHECK (auth.uid() = user_id);
DROP POLICY IF EXISTS "operator_tasks_update_own" ON public.operator_tasks;
CREATE POLICY "operator_tasks_update_own" ON public.operator_tasks
  FOR UPDATE USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);
DROP POLICY IF EXISTS "operator_tasks_delete_own" ON public.operator_tasks;
CREATE POLICY "operator_tasks_delete_own" ON public.operator_tasks
  FOR DELETE USING (auth.uid() = user_id);

CREATE TABLE IF NOT EXISTS public.operator_steps (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
  task_id uuid NOT NULL REFERENCES public.operator_tasks(id) ON DELETE CASCADE,
  step_index integer NOT NULL,
  title text NOT NULL,
  environment text NOT NULL DEFAULT 'cloud' CHECK (environment IN ('cloud', 'local')),
  tool_name text NOT NULL,
  arguments jsonb NOT NULL DEFAULT '{}'::jsonb,
  policy_category text NOT NULL DEFAULT 'READ' CHECK (policy_category IN ('READ', 'PREPARE', 'EXECUTE')),
  approval_scope text NOT NULL DEFAULT 'none' CHECK (approval_scope IN ('none', 'task', 'individual')),
  status text NOT NULL DEFAULT 'pending' CHECK (
    status IN (
      'pending', 'awaiting_approval', 'waiting_local',
      'running', 'completed', 'failed', 'skipped', 'cancelled'
    )
  ),
  depends_on integer[] NOT NULL DEFAULT '{}'::integer[],
  approval_id uuid REFERENCES public.approvals(id) ON DELETE SET NULL,
  desktop_command_id uuid REFERENCES public.desktop_commands(id) ON DELETE SET NULL,
  result jsonb NOT NULL DEFAULT '{}'::jsonb,
  error_message text,
  verified boolean NOT NULL DEFAULT false,
  started_at timestamptz,
  completed_at timestamptz
);

CREATE INDEX IF NOT EXISTS idx_operator_steps_task_idx
  ON public.operator_steps (task_id, step_index);

ALTER TABLE public.operator_steps ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "operator_steps_select_own" ON public.operator_steps;
CREATE POLICY "operator_steps_select_own" ON public.operator_steps
  FOR SELECT USING (auth.uid() = user_id);
DROP POLICY IF EXISTS "operator_steps_insert_own" ON public.operator_steps;
CREATE POLICY "operator_steps_insert_own" ON public.operator_steps
  FOR INSERT WITH CHECK (auth.uid() = user_id);
DROP POLICY IF EXISTS "operator_steps_update_own" ON public.operator_steps;
CREATE POLICY "operator_steps_update_own" ON public.operator_steps
  FOR UPDATE USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);
DROP POLICY IF EXISTS "operator_steps_delete_own" ON public.operator_steps;
CREATE POLICY "operator_steps_delete_own" ON public.operator_steps
  FOR DELETE USING (auth.uid() = user_id);

-- Extend approvals for task-level & individual policy-enforced authorizations
ALTER TABLE public.approvals
  ADD COLUMN IF NOT EXISTS task_id uuid REFERENCES public.operator_tasks(id) ON DELETE SET NULL,
  ADD COLUMN IF NOT EXISTS step_id uuid REFERENCES public.operator_steps(id) ON DELETE SET NULL,
  ADD COLUMN IF NOT EXISTS approval_scope text NOT NULL DEFAULT 'action' CHECK (approval_scope IN ('action', 'task')),
  ADD COLUMN IF NOT EXISTS target_service text,
  ADD COLUMN IF NOT EXISTS consequences text,
  ADD COLUMN IF NOT EXISTS expires_at timestamptz;

-- Extend desktop_agents for visible/background execution mode & pause control
ALTER TABLE public.desktop_agents
  ADD COLUMN IF NOT EXISTS execution_mode text NOT NULL DEFAULT 'visible' CHECK (execution_mode IN ('visible', 'background')),
  ADD COLUMN IF NOT EXISTS paused boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS allowed_roots text[] NOT NULL DEFAULT '{}'::text[];

-- Extend desktop_commands for hybrid task coordination & idempotency
ALTER TABLE public.desktop_commands
  ADD COLUMN IF NOT EXISTS task_id uuid REFERENCES public.operator_tasks(id) ON DELETE SET NULL,
  ADD COLUMN IF NOT EXISTS step_id uuid REFERENCES public.operator_steps(id) ON DELETE SET NULL,
  ADD COLUMN IF NOT EXISTS execution_mode text NOT NULL DEFAULT 'visible' CHECK (execution_mode IN ('visible', 'background')),
  ADD COLUMN IF NOT EXISTS idempotency_key text;

-- Extend drive_documents for folder hierarchy & sync error reporting
ALTER TABLE public.drive_documents
  ADD COLUMN IF NOT EXISTS folder_id text,
  ADD COLUMN IF NOT EXISTS status text NOT NULL DEFAULT 'indexed' CHECK (status IN ('indexed', 'error', 'deleted')),
  ADD COLUMN IF NOT EXISTS error_message text;

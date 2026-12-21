-- Smiley Objective 7: Desktop Agent & Computer Control
-- Protected by Row Level Security (auth.uid() = user_id)

CREATE TABLE IF NOT EXISTS public.desktop_agents (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
  device_name text NOT NULL CHECK (char_length(trim(device_name)) > 0),
  token_hash text NOT NULL,
  capabilities jsonb NOT NULL DEFAULT '{}'::jsonb,
  status text NOT NULL DEFAULT 'offline' CHECK (status IN ('online', 'offline', 'busy')),
  current_operation text,
  last_seen_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE public.desktop_agents ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "desktop_agents_select_own" ON public.desktop_agents;
CREATE POLICY "desktop_agents_select_own" ON public.desktop_agents
  FOR SELECT USING (auth.uid() = user_id);
DROP POLICY IF EXISTS "desktop_agents_insert_own" ON public.desktop_agents;
CREATE POLICY "desktop_agents_insert_own" ON public.desktop_agents
  FOR INSERT WITH CHECK (auth.uid() = user_id);
DROP POLICY IF EXISTS "desktop_agents_update_own" ON public.desktop_agents;
CREATE POLICY "desktop_agents_update_own" ON public.desktop_agents
  FOR UPDATE USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);
DROP POLICY IF EXISTS "desktop_agents_delete_own" ON public.desktop_agents;
CREATE POLICY "desktop_agents_delete_own" ON public.desktop_agents
  FOR DELETE USING (auth.uid() = user_id);

CREATE TABLE IF NOT EXISTS public.desktop_commands (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
  agent_id uuid NOT NULL REFERENCES public.desktop_agents(id) ON DELETE CASCADE,
  tool_name text NOT NULL,
  arguments jsonb NOT NULL DEFAULT '{}'::jsonb,
  status text NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending', 'running', 'completed', 'failed', 'cancelled')),
  result jsonb NOT NULL DEFAULT '{}'::jsonb,
  error_message text,
  created_at timestamptz NOT NULL DEFAULT now(),
  completed_at timestamptz
);

CREATE INDEX IF NOT EXISTS idx_desktop_commands_agent_status
  ON public.desktop_commands (agent_id, status, created_at);

ALTER TABLE public.desktop_commands ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "desktop_commands_select_own" ON public.desktop_commands;
CREATE POLICY "desktop_commands_select_own" ON public.desktop_commands
  FOR SELECT USING (auth.uid() = user_id);
DROP POLICY IF EXISTS "desktop_commands_insert_own" ON public.desktop_commands;
CREATE POLICY "desktop_commands_insert_own" ON public.desktop_commands
  FOR INSERT WITH CHECK (auth.uid() = user_id);
DROP POLICY IF EXISTS "desktop_commands_update_own" ON public.desktop_commands;
CREATE POLICY "desktop_commands_update_own" ON public.desktop_commands
  FOR UPDATE USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);

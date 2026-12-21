-- Smiley Part 2: Multi-Account Google Integrations, Multi-Repo GitHub & WhatsApp History
-- Preserves all existing data and RLS policies.

-- 1. Upgrade integrations for multiple Google accounts per user
ALTER TABLE public.integrations
  DROP CONSTRAINT IF EXISTS integrations_user_id_provider_key;

ALTER TABLE public.integrations
  ADD COLUMN IF NOT EXISTS account_label text,
  ADD COLUMN IF NOT EXISTS services text[] NOT NULL DEFAULT ARRAY['gmail', 'calendar']::text[];

CREATE UNIQUE INDEX IF NOT EXISTS idx_integrations_user_provider_email
  ON public.integrations (user_id, provider, COALESCE(account_email, ''));

-- 2. Make messages & calendar_events account-aware
ALTER TABLE public.messages
  ADD COLUMN IF NOT EXISTS integration_id uuid REFERENCES public.integrations(id) ON DELETE CASCADE,
  ADD COLUMN IF NOT EXISTS account_email text;

ALTER TABLE public.calendar_events
  ADD COLUMN IF NOT EXISTS integration_id uuid REFERENCES public.integrations(id) ON DELETE CASCADE,
  ADD COLUMN IF NOT EXISTS account_email text;

CREATE INDEX IF NOT EXISTS idx_messages_integration ON public.messages (user_id, integration_id);
CREATE INDEX IF NOT EXISTS idx_calendar_integration ON public.calendar_events (user_id, integration_id);

-- 3. Multi-repository GitHub monitoring
CREATE TABLE IF NOT EXISTS public.github_repos (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
  owner text NOT NULL,
  repo text NOT NULL,
  label text,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (user_id, owner, repo)
);

ALTER TABLE public.github_repos ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "github_repos_select_own" ON public.github_repos;
CREATE POLICY "github_repos_select_own" ON public.github_repos
  FOR SELECT USING (auth.uid() = user_id);
DROP POLICY IF EXISTS "github_repos_insert_own" ON public.github_repos;
CREATE POLICY "github_repos_insert_own" ON public.github_repos
  FOR INSERT WITH CHECK (auth.uid() = user_id);
DROP POLICY IF EXISTS "github_repos_delete_own" ON public.github_repos;
CREATE POLICY "github_repos_delete_own" ON public.github_repos
  FOR DELETE USING (auth.uid() = user_id);

-- 4. WhatsApp Business message history
CREATE TABLE IF NOT EXISTS public.whatsapp_messages (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
  direction text NOT NULL CHECK (direction IN ('inbound', 'outbound')),
  phone_number text NOT NULL,
  contact_name text,
  body text NOT NULL DEFAULT '',
  external_id text,
  status text NOT NULL DEFAULT 'received'
    CHECK (status IN ('received', 'queued', 'sent', 'failed')),
  created_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE public.whatsapp_messages ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "whatsapp_messages_select_own" ON public.whatsapp_messages;
CREATE POLICY "whatsapp_messages_select_own" ON public.whatsapp_messages
  FOR SELECT USING (auth.uid() = user_id);
DROP POLICY IF EXISTS "whatsapp_messages_insert_own" ON public.whatsapp_messages;
CREATE POLICY "whatsapp_messages_insert_own" ON public.whatsapp_messages
  FOR INSERT WITH CHECK (auth.uid() = user_id);

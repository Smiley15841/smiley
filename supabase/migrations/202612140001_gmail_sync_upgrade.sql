-- Smiley Phase 1: Gmail Incremental Sync (historyId), Sync Status & Full Message Fields
-- Preserves all existing tables and RLS policies.

ALTER TABLE public.integrations
  ADD COLUMN IF NOT EXISTS gmail_history_id text,
  ADD COLUMN IF NOT EXISTS sync_error text;

ALTER TABLE public.messages
  ADD COLUMN IF NOT EXISTS recipients text[] NOT NULL DEFAULT '{}'::text[],
  ADD COLUMN IF NOT EXISTS body_text text,
  ADD COLUMN IF NOT EXISTS labels text[] NOT NULL DEFAULT '{}'::text[],
  ADD COLUMN IF NOT EXISTS is_unread boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS is_important boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS is_sent boolean NOT NULL DEFAULT false;

CREATE INDEX IF NOT EXISTS idx_messages_user_unread ON public.messages (user_id, is_unread);
CREATE INDEX IF NOT EXISTS idx_messages_user_thread ON public.messages (user_id, thread_id);

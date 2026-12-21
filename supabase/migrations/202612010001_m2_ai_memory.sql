-- Smiley M2.1: Persistent AI Memory & Token Usage Tracking
-- Tables: ai_memories, ai_usage_logs (both protected by Row Level Security)

-- ============================================================================
-- 1. AI MEMORIES (Persistent personal & project knowledge for RAG)
-- ============================================================================
CREATE TABLE IF NOT EXISTS public.ai_memories (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
  source_type text NOT NULL DEFAULT 'note'
    CHECK (source_type IN ('note', 'decision', 'preference', 'project', 'task', 'daily_log')),
  source_id uuid,
  title text NOT NULL CHECK (char_length(trim(title)) > 0),
  content text NOT NULL CHECK (char_length(trim(content)) > 0),
  tags text[] NOT NULL DEFAULT '{}'::text[],
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_ai_memories_user_type ON public.ai_memories (user_id, source_type, created_at DESC);

DROP TRIGGER IF EXISTS trg_ai_memories_updated_at ON public.ai_memories;
CREATE TRIGGER trg_ai_memories_updated_at
  BEFORE UPDATE ON public.ai_memories
  FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

ALTER TABLE public.ai_memories ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "ai_memories_select_own" ON public.ai_memories;
CREATE POLICY "ai_memories_select_own" ON public.ai_memories
  FOR SELECT USING (auth.uid() = user_id);
DROP POLICY IF EXISTS "ai_memories_insert_own" ON public.ai_memories;
CREATE POLICY "ai_memories_insert_own" ON public.ai_memories
  FOR INSERT WITH CHECK (auth.uid() = user_id);
DROP POLICY IF EXISTS "ai_memories_update_own" ON public.ai_memories;
CREATE POLICY "ai_memories_update_own" ON public.ai_memories
  FOR UPDATE USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);
DROP POLICY IF EXISTS "ai_memories_delete_own" ON public.ai_memories;
CREATE POLICY "ai_memories_delete_own" ON public.ai_memories
  FOR DELETE USING (auth.uid() = user_id);

-- ============================================================================
-- 2. AI USAGE LOGS (Token & request tracking per provider/feature)
-- ============================================================================
CREATE TABLE IF NOT EXISTS public.ai_usage_logs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
  provider text NOT NULL,
  model text NOT NULL,
  feature text NOT NULL,
  prompt_tokens integer NOT NULL DEFAULT 0 CHECK (prompt_tokens >= 0),
  completion_tokens integer NOT NULL DEFAULT 0 CHECK (completion_tokens >= 0),
  total_tokens integer NOT NULL DEFAULT 0 CHECK (total_tokens >= 0),
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_ai_usage_logs_user_created ON public.ai_usage_logs (user_id, created_at DESC);

ALTER TABLE public.ai_usage_logs ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "ai_usage_logs_select_own" ON public.ai_usage_logs;
CREATE POLICY "ai_usage_logs_select_own" ON public.ai_usage_logs
  FOR SELECT USING (auth.uid() = user_id);
DROP POLICY IF EXISTS "ai_usage_logs_insert_own" ON public.ai_usage_logs;
CREATE POLICY "ai_usage_logs_insert_own" ON public.ai_usage_logs
  FOR INSERT WITH CHECK (auth.uid() = user_id);

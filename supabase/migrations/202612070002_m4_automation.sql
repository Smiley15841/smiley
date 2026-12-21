-- Smiley M4.1: Notifications, Reminders & Periodic Reviews
-- All user-owned tables protected by Row Level Security (auth.uid() = user_id)

-- ============================================================================
-- 1. NOTIFICATIONS (Reminders, overdue alerts, follow-ups, & conflicts)
-- ============================================================================
CREATE TABLE IF NOT EXISTS public.notifications (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
  kind text NOT NULL
    CHECK (kind IN ('reminder', 'overdue_task', 'follow_up', 'deadline', 'conflict', 'review')),
  severity text NOT NULL DEFAULT 'info'
    CHECK (severity IN ('info', 'warning', 'urgent')),
  title text NOT NULL CHECK (char_length(trim(title)) > 0),
  body text NOT NULL DEFAULT '',
  entity_type text,
  entity_id uuid,
  is_read boolean NOT NULL DEFAULT false,
  scheduled_for timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_notifications_user_read_created
  ON public.notifications (user_id, is_read, created_at DESC);

ALTER TABLE public.notifications ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "notifications_select_own" ON public.notifications;
CREATE POLICY "notifications_select_own" ON public.notifications
  FOR SELECT USING (auth.uid() = user_id);
DROP POLICY IF EXISTS "notifications_insert_own" ON public.notifications;
CREATE POLICY "notifications_insert_own" ON public.notifications
  FOR INSERT WITH CHECK (auth.uid() = user_id);
DROP POLICY IF EXISTS "notifications_update_own" ON public.notifications;
CREATE POLICY "notifications_update_own" ON public.notifications
  FOR UPDATE USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);
DROP POLICY IF EXISTS "notifications_delete_own" ON public.notifications;
CREATE POLICY "notifications_delete_own" ON public.notifications
  FOR DELETE USING (auth.uid() = user_id);

-- ============================================================================
-- 2. REVIEWS (Daily & Weekly productivity reviews)
-- ============================================================================
CREATE TABLE IF NOT EXISTS public.reviews (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
  review_type text NOT NULL CHECK (review_type IN ('daily', 'weekly')),
  period_start date NOT NULL,
  period_end date NOT NULL,
  completed_tasks_count integer NOT NULL DEFAULT 0 CHECK (completed_tasks_count >= 0),
  overdue_tasks_count integer NOT NULL DEFAULT 0 CHECK (overdue_tasks_count >= 0),
  open_commitments_count integer NOT NULL DEFAULT 0 CHECK (open_commitments_count >= 0),
  summary text NOT NULL,
  highlights jsonb NOT NULL DEFAULT '[]'::jsonb,
  next_focus text,
  generated_by text NOT NULL DEFAULT 'system',
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_reviews_user_type_created
  ON public.reviews (user_id, review_type, created_at DESC);

ALTER TABLE public.reviews ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "reviews_select_own" ON public.reviews;
CREATE POLICY "reviews_select_own" ON public.reviews
  FOR SELECT USING (auth.uid() = user_id);
DROP POLICY IF EXISTS "reviews_insert_own" ON public.reviews;
CREATE POLICY "reviews_insert_own" ON public.reviews
  FOR INSERT WITH CHECK (auth.uid() = user_id);
DROP POLICY IF EXISTS "reviews_delete_own" ON public.reviews;
CREATE POLICY "reviews_delete_own" ON public.reviews
  FOR DELETE USING (auth.uid() = user_id);

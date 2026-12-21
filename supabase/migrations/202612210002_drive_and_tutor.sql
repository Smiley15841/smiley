-- Smiley Part B: Google Drive Knowledge Base & Personal AI Tutor
-- All tables protected by Row Level Security (auth.uid() = user_id)

CREATE TABLE IF NOT EXISTS public.drive_documents (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
  integration_id uuid REFERENCES public.integrations(id) ON DELETE CASCADE,
  external_file_id text NOT NULL,
  name text NOT NULL,
  mime_type text NOT NULL,
  web_view_link text,
  modified_time text,
  content_hash text,
  last_indexed_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (user_id, external_file_id)
);

ALTER TABLE public.drive_documents ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "drive_documents_select_own" ON public.drive_documents;
CREATE POLICY "drive_documents_select_own" ON public.drive_documents
  FOR SELECT USING (auth.uid() = user_id);
DROP POLICY IF EXISTS "drive_documents_insert_own" ON public.drive_documents;
CREATE POLICY "drive_documents_insert_own" ON public.drive_documents
  FOR INSERT WITH CHECK (auth.uid() = user_id);
DROP POLICY IF EXISTS "drive_documents_update_own" ON public.drive_documents;
CREATE POLICY "drive_documents_update_own" ON public.drive_documents
  FOR UPDATE USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);
DROP POLICY IF EXISTS "drive_documents_delete_own" ON public.drive_documents;
CREATE POLICY "drive_documents_delete_own" ON public.drive_documents
  FOR DELETE USING (auth.uid() = user_id);

CREATE TABLE IF NOT EXISTS public.drive_chunks (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
  document_id uuid NOT NULL REFERENCES public.drive_documents(id) ON DELETE CASCADE,
  document_name text NOT NULL,
  chunk_index integer NOT NULL,
  heading text,
  page_or_slide text,
  content text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_drive_chunks_doc ON public.drive_chunks (document_id, chunk_index);

ALTER TABLE public.drive_chunks ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "drive_chunks_select_own" ON public.drive_chunks;
CREATE POLICY "drive_chunks_select_own" ON public.drive_chunks
  FOR SELECT USING (auth.uid() = user_id);
DROP POLICY IF EXISTS "drive_chunks_insert_own" ON public.drive_chunks;
CREATE POLICY "drive_chunks_insert_own" ON public.drive_chunks
  FOR INSERT WITH CHECK (auth.uid() = user_id);
DROP POLICY IF EXISTS "drive_chunks_delete_own" ON public.drive_chunks;
CREATE POLICY "drive_chunks_delete_own" ON public.drive_chunks
  FOR DELETE USING (auth.uid() = user_id);

CREATE TABLE IF NOT EXISTS public.tutor_units (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
  title text NOT NULL CHECK (char_length(trim(title)) > 0),
  description text,
  document_ids uuid[] NOT NULL DEFAULT '{}'::uuid[],
  topics jsonb NOT NULL DEFAULT '[]'::jsonb,
  current_topic_index integer NOT NULL DEFAULT 0,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE public.tutor_units ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "tutor_units_select_own" ON public.tutor_units;
CREATE POLICY "tutor_units_select_own" ON public.tutor_units
  FOR SELECT USING (auth.uid() = user_id);
DROP POLICY IF EXISTS "tutor_units_insert_own" ON public.tutor_units;
CREATE POLICY "tutor_units_insert_own" ON public.tutor_units
  FOR INSERT WITH CHECK (auth.uid() = user_id);
DROP POLICY IF EXISTS "tutor_units_update_own" ON public.tutor_units;
CREATE POLICY "tutor_units_update_own" ON public.tutor_units
  FOR UPDATE USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);
DROP POLICY IF EXISTS "tutor_units_delete_own" ON public.tutor_units;
CREATE POLICY "tutor_units_delete_own" ON public.tutor_units
  FOR DELETE USING (auth.uid() = user_id);

CREATE TABLE IF NOT EXISTS public.tutor_sessions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
  unit_id uuid NOT NULL REFERENCES public.tutor_units(id) ON DELETE CASCADE,
  topic_title text NOT NULL,
  lesson_content text NOT NULL DEFAULT '',
  citations jsonb NOT NULL DEFAULT '[]'::jsonb,
  quiz_questions jsonb NOT NULL DEFAULT '[]'::jsonb,
  score integer,
  weak_areas text[] NOT NULL DEFAULT '{}'::text[],
  completed boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE public.tutor_sessions ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "tutor_sessions_select_own" ON public.tutor_sessions;
CREATE POLICY "tutor_sessions_select_own" ON public.tutor_sessions
  FOR SELECT USING (auth.uid() = user_id);
DROP POLICY IF EXISTS "tutor_sessions_insert_own" ON public.tutor_sessions;
CREATE POLICY "tutor_sessions_insert_own" ON public.tutor_sessions
  FOR INSERT WITH CHECK (auth.uid() = user_id);
DROP POLICY IF EXISTS "tutor_sessions_update_own" ON public.tutor_sessions;
CREATE POLICY "tutor_sessions_update_own" ON public.tutor_sessions
  FOR UPDATE USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);

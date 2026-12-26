import { supabase } from "./supabase";

const configuredUrl = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim().replace(/\/+$/, "");
// localhost is only a fallback for `npm run dev`; a production build must be configured.
export const API_BASE_URL = configuredUrl || (import.meta.env.DEV ? "http://localhost:8000" : "");

const GET_TIMEOUT_MS = 90_000; // Render free tier can take about a minute to wake

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
    this.name = "ApiError";
  }
}

/** True for failures worth retrying: network/CORS errors, timeouts, gateway errors. */
export function isTransientError(error: unknown): boolean {
  if (error instanceof ApiError) return [502, 503, 504].includes(error.status);
  return error instanceof TypeError || (error instanceof DOMException && error.name === "TimeoutError");
}

export const retryTransient = (failureCount: number, error: unknown) =>
  failureCount < 4 && isTransientError(error);

export interface AIStatusResponse {
  provider: string;
  model: string;
  configured: boolean;
  is_local: boolean;
  free_tier_only: boolean;
  message: string;
}

export interface HealthResponse {
  status: string;
  service: string;
  environment: string;
}

export interface ApiProject {
  id: string;
  user_id: string;
  name: string;
  description: string | null;
  status: "active" | "on_hold" | "blocked" | "completed" | "archived";
  priority: "low" | "medium" | "high" | "critical";
  progress: number;
  target_date: string | null;
  next_action: string | null;
  blocker_reason: string | null;
  created_at: string;
  updated_at: string;
}

export interface ApiTask {
  id: string;
  user_id: string;
  project_id: string | null;
  milestone_id: string | null;
  title: string;
  description: string | null;
  status: "todo" | "in_progress" | "blocked" | "done" | "cancelled";
  priority: "low" | "medium" | "high" | "urgent";
  due_at: string | null;
  estimated_minutes: number | null;
  actual_minutes: number | null;
  source: string;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ApiApproval {
  id: string;
  user_id: string;
  project_id: string | null;
  action_type: string;
  title: string;
  description: string | null;
  payload: Record<string, unknown>;
  payload_hash: string | null;
  status: "pending" | "approved" | "rejected" | "executed" | "expired" | "failed";
  requested_by: string;
  decision_note: string | null;
  decided_at: string | null;
  executed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ApiActivityLog {
  id: string;
  user_id: string;
  entity_type: string;
  entity_id: string | null;
  action: string;
  actor: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface ApiAiMemory {
  id: string;
  user_id: string;
  source_type: "note" | "decision" | "preference" | "project" | "task" | "daily_log";
  source_id: string | null;
  title: string;
  content: string;
  tags: string[];
  created_at: string;
  updated_at: string;
}

export interface ApiAiUsageSummary {
  total_requests: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  recent_logs: Array<{
    id: string;
    provider: string;
    model: string;
    feature: string;
    prompt_tokens: number;
    completion_tokens: number;
    total_tokens: number;
    created_at: string;
  }>;
}

export interface ApiParsedTask {
  title: string;
  priority: "low" | "medium" | "high" | "urgent";
  due_at: string | null;
  estimated_minutes: number | null;
  project_id: string | null;
  project_name: string | null;
  reasoning: string;
  provider: string;
  model: string;
}

export interface ApiBriefing {
  log_date: string;
  summary: string;
  recommended_next_action: string;
  open_tasks_count: number;
  blocked_projects_count: number;
  pending_approvals_count: number;
  provider: string;
  model: string;
}

export interface ApiGoogleAccount {
  id: string;
  provider: string;
  account_email: string | null;
  account_label: string | null;
  services: string[];
  scopes: string[];
  status: string;
  connected: boolean;
  last_synced_at: string | null;
  gmail_history_id?: string | null;
  sync_error?: string | null;
}

export interface ApiGoogleStatus {
  oauth_configured: boolean;
  connected: boolean;
  status: string;
  account_email: string | null;
  scopes: string[];
  last_synced_at: string | null;
  gmail_history_id?: string | null;
  sync_error?: string | null;
  accounts_count?: number;
  accounts?: ApiGoogleAccount[];
}

export interface ApiMessage {
  id: string;
  user_id: string;
  integration_id?: string | null;
  account_email?: string | null;
  provider: string;
  external_id: string;
  thread_id: string | null;
  sender_name: string | null;
  sender_email: string | null;
  recipients?: string[];
  subject: string;
  snippet: string | null;
  body_text?: string | null;
  labels?: string[];
  is_unread?: boolean;
  is_important?: boolean;
  is_sent?: boolean;
  ai_summary: string | null;
  category: "urgent" | "needs_reply" | "fyi" | "newsletter" | "other";
  needs_reply: boolean;
  received_at: string | null;
}

export interface ApiCalendarEvent {
  id: string;
  external_id: string;
  title: string;
  description: string | null;
  start_at: string;
  end_at: string;
  location: string | null;
  status: string;
  response_status: string;
}

export interface ApiScheduleConflict {
  event_a_title: string;
  event_b_title: string;
  overlap_start: string;
  overlap_end: string;
}

export interface ApiCommitment {
  id: string;
  user_id: string;
  title: string;
  description: string | null;
  direction: "made_by_me" | "owed_to_me";
  status: "open" | "fulfilled" | "overdue" | "cancelled";
  due_at: string | null;
  source_ref: string | null;
  created_at: string;
}

export interface ApiScheduleOverview {
  events: ApiCalendarEvent[];
  conflicts: ApiScheduleConflict[];
  commitments: ApiCommitment[];
}

export interface ApiNotification {
  id: string;
  user_id: string;
  kind: "reminder" | "overdue_task" | "follow_up" | "deadline" | "conflict" | "review";
  severity: "info" | "warning" | "urgent";
  title: string;
  body: string;
  is_read: boolean;
  scheduled_for: string | null;
  created_at: string;
}

export interface ApiReview {
  id: string;
  user_id: string;
  review_type: "daily" | "weekly";
  period_start: string;
  period_end: string;
  completed_tasks_count: number;
  overdue_tasks_count: number;
  open_commitments_count: number;
  summary: string;
  highlights: string[];
  next_focus: string | null;
  generated_by: string;
  created_at: string;
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token;

  const headers = new Headers(init?.headers);
  headers.set("Content-Type", "application/json");
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  if (!API_BASE_URL) {
    throw new Error("VITE_API_BASE_URL was not set when this site was built.");
  }

  const url = `${API_BASE_URL}${path}`;
  const isGet = !init?.method || init.method === "GET";
  // Only reads get a default timeout; AI and sync POSTs may legitimately run long.
  const signal = init?.signal ?? (isGet ? AbortSignal.timeout(GET_TIMEOUT_MS) : undefined);

  let response: Response;
  try {
    response = await fetch(url, { ...init, headers, signal });
  } catch (error) {
    if (import.meta.env.DEV) console.warn(`[api] request failed: ${url}`, error);
    throw error;
  }

  if (!response.ok) {
    const text = await response.text();
    if (import.meta.env.DEV) console.warn(`[api] ${response.status} from ${url}`);
    throw new ApiError(text || `API error ${response.status}`, response.status);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export const fetchBackendHealth = () => apiFetch<HealthResponse>("/health");
export const fetchAIStatus = () => apiFetch<AIStatusResponse>("/api/v1/ai/status");

export const fetchProjects = () => apiFetch<ApiProject[]>("/api/v1/projects");
export const createProjectApi = (body: {
  name: string;
  description?: string;
  priority: ApiProject["priority"];
  target_date?: string | null;
  next_action?: string;
}) =>
  apiFetch<ApiProject>("/api/v1/projects", {
    method: "POST",
    body: JSON.stringify(body),
  });

export const updateProjectApi = (
  projectId: string,
  body: {
    name?: string;
    description?: string | null;
    status?: ApiProject["status"];
    priority?: ApiProject["priority"];
    progress?: number;
    target_date?: string | null;
    next_action?: string | null;
    blocker_reason?: string | null;
  }
) =>
  apiFetch<ApiProject>(`/api/v1/projects/${projectId}`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });

export const deleteProjectApi = (projectId: string) =>
  apiFetch<void>(`/api/v1/projects/${projectId}`, {
    method: "DELETE",
  });

export const fetchTasks = () => apiFetch<ApiTask[]>("/api/v1/tasks");
export const createTaskApi = (body: {
  title: string;
  priority: ApiTask["priority"];
  due_at?: string | null;
  estimated_minutes?: number | null;
  project_id?: string | null;
}) =>
  apiFetch<ApiTask>("/api/v1/tasks", {
    method: "POST",
    body: JSON.stringify(body),
  });

export const updateTaskApi = (
  taskId: string,
  body: { status?: ApiTask["status"]; actual_minutes?: number }
) =>
  apiFetch<ApiTask>(`/api/v1/tasks/${taskId}`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });

export const deleteTaskApi = (taskId: string) =>
  apiFetch<void>(`/api/v1/tasks/${taskId}`, {
    method: "DELETE",
  });

export const fetchApprovals = () => apiFetch<ApiApproval[]>("/api/v1/approvals");
export const decideApprovalApi = (
  approvalId: string,
  decision: "approved" | "rejected",
  decisionNote?: string
) =>
  apiFetch<ApiApproval>(`/api/v1/approvals/${approvalId}/decide`, {
    method: "POST",
    body: JSON.stringify({ decision, decision_note: decisionNote || null }),
  });

export const fetchActivityLogs = (limit = 50) =>
  apiFetch<ApiActivityLog[]>(`/api/v1/activity?limit=${limit}`);

export const fetchAiMemories = () => apiFetch<ApiAiMemory[]>("/api/v1/ai/memories");
export const createAiMemoryApi = (body: {
  source_type: ApiAiMemory["source_type"];
  title: string;
  content: string;
  tags?: string[];
}) =>
  apiFetch<ApiAiMemory>("/api/v1/ai/memories", {
    method: "POST",
    body: JSON.stringify(body),
  });

export const deleteAiMemoryApi = (memoryId: string) =>
  apiFetch<void>(`/api/v1/ai/memories/${memoryId}`, {
    method: "DELETE",
  });

export const fetchAiUsage = () => apiFetch<ApiAiUsageSummary>("/api/v1/ai/usage");

export const parseNaturalLanguageTaskApi = (instruction: string) =>
  apiFetch<ApiParsedTask>("/api/v1/ai/parse-task", {
    method: "POST",
    body: JSON.stringify({ instruction }),
  });

export const generateDailyBriefingApi = () =>
  apiFetch<ApiBriefing>("/api/v1/ai/briefing", {
    method: "POST",
  });

export const fetchGoogleStatus = () =>
  apiFetch<ApiGoogleStatus>("/api/v1/integrations/google/status");

export const fetchGoogleAuthUrl = (services?: string[]) => {
  const qs = services?.length ? `?services=${encodeURIComponent(services.join(","))}` : "";
  return apiFetch<{ url: string }>(`/api/v1/integrations/google/auth-url${qs}`);
};

export const exchangeGoogleCodeApi = (code: string, state: string, accountLabel?: string) =>
  apiFetch<ApiGoogleStatus>("/api/v1/integrations/google/exchange", {
    method: "POST",
    body: JSON.stringify({ code, state, account_label: accountLabel || null }),
  });

export const disconnectGoogleAccountApi = (integrationId: string) =>
  apiFetch<ApiGoogleStatus>(`/api/v1/integrations/google/accounts/${integrationId}`, {
    method: "DELETE",
  });

export const disconnectGoogleApi = () =>
  apiFetch<ApiGoogleStatus>("/api/v1/integrations/google", {
    method: "DELETE",
  });

export const fetchMessagesApi = (params?: {
  box?: "all" | "inbox" | "unread" | "important" | "sent";
  category?: string;
  integration_id?: string;
  q?: string;
}) => {
  const qs = new URLSearchParams();
  if (params?.box && params.box !== "all") qs.set("box", params.box);
  if (params?.category && params.category !== "all") qs.set("category", params.category);
  if (params?.integration_id) qs.set("integration_id", params.integration_id);
  if (params?.q?.trim()) qs.set("q", params.q.trim());
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<ApiMessage[]>(`/api/v1/communications/messages${suffix}`);
};

export const fetchThreadMessagesApi = (threadId: string) =>
  apiFetch<ApiMessage[]>(`/api/v1/communications/threads/${threadId}`);

export const syncGmailApi = (fullSync = false) =>
  apiFetch<{
    synced_count: number;
    categorized_with_ai: boolean;
    sync_mode: string;
    history_id?: string | null;
  }>(`/api/v1/communications/sync${fullSync ? "?full_sync=true" : ""}`, {
    method: "POST",
  });

export const draftReplyApi = (messageId: string, instructions?: string) =>
  apiFetch<{
    approval_id: string;
    to_email: string;
    subject: string;
    body: string;
    status: string;
  }>(`/api/v1/communications/messages/${messageId}/draft-reply`, {
    method: "POST",
    body: JSON.stringify({ instructions: instructions || null }),
  });

export const editApprovalApi = (
  approvalId: string,
  body: { title?: string; description?: string; payload?: Record<string, unknown> }
) =>
  apiFetch<ApiApproval>(`/api/v1/approvals/${approvalId}`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });

export const executeApprovalApi = (approvalId: string) =>
  apiFetch<ApiApproval>(`/api/v1/approvals/${approvalId}/execute`, {
    method: "POST",
  });

export const proposeCalendarEventApi = (body: {
  integration_id?: string | null;
  action: "create" | "cancel";
  title: string;
  start_at?: string;
  end_at?: string;
  location?: string;
}) =>
  apiFetch<{ approval_id: string; status: string }>("/api/v1/schedule/events/propose", {
    method: "POST",
    body: JSON.stringify(body),
  });

export const fetchProductivityAnalyticsApi = () =>
  apiFetch<{
    total_tasks: number;
    completed_tasks: number;
    overdue_tasks: number;
    completion_rate_pct: number;
    workload_status: string;
  }>("/api/v1/analytics/productivity");

export const optimizeScheduleApi = () =>
  apiFetch<{
    sleep_window_protected: string;
    recommended_slots: Array<{
      task_id: string;
      task_title: string;
      priority: string;
      estimated_minutes: number;
      suggested_start: string;
      suggested_end: string;
    }>;
  }>("/api/v1/analytics/schedule-optimize", { method: "POST" });

export const browseDriveFilesApi = (integrationId?: string, q?: string) => {
  const qs = new URLSearchParams();
  if (integrationId) qs.set("integration_id", integrationId);
  if (q?.trim()) qs.set("q", q.trim());
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<
    Array<{
      id: string;
      name: string;
      mimeType: string;
      modifiedTime?: string;
      webViewLink?: string;
    }>
  >(`/api/v1/drive/files${suffix}`);
};

export const indexDriveFileApi = (body: {
  integration_id?: string;
  external_file_id: string;
  name: string;
  mime_type: string;
  web_view_link?: string;
  modified_time?: string;
}) =>
  apiFetch<{ document_id: string; status: string; chunks_count: number }>(
    "/api/v1/drive/index",
    { method: "POST", body: JSON.stringify(body) }
  );

export const fetchIndexedDocumentsApi = () =>
  apiFetch<Array<{ id: string; name: string; mime_type: string; web_view_link?: string }>>(
    "/api/v1/drive/documents"
  );

export const fetchTutorUnitsApi = () =>
  apiFetch<
    Array<{
      id: string;
      title: string;
      topics: string[];
      current_topic_index: number;
      document_ids: string[];
    }>
  >("/api/v1/tutor/units");

export const createTutorUnitApi = (body: {
  title: string;
  document_ids: string[];
  topics: string[];
}) =>
  apiFetch<{ id: string; title: string }>("/api/v1/tutor/units", {
    method: "POST",
    body: JSON.stringify(body),
  });

export const teachTutorUnitApi = (
  unitId: string,
  body: { question?: string; advance_topic?: boolean }
) =>
  apiFetch<{
    topic_title: string;
    lesson: string;
    citations: Array<{ document_name: string; heading?: string; page_or_slide?: string }>;
  }>(`/api/v1/tutor/units/${unitId}/teach`, {
    method: "POST",
    body: JSON.stringify(body),
  });

export const quizTutorUnitApi = (unitId: string) =>
  apiFetch<{
    unit_title: string;
    questions: Array<{ question: string; expected_points: string }>;
  }>(`/api/v1/tutor/units/${unitId}/quiz`, { method: "POST" });

export const proposeDriveDocApi = (body: {
  integration_id?: string;
  title: string;
  content: string;
}) =>
  apiFetch<{ approval_id: string; status: string }>("/api/v1/drive/propose-create", {
    method: "POST",
    body: JSON.stringify(body),
  });

export const fetchScheduleOverviewApi = () =>
  apiFetch<ApiScheduleOverview>("/api/v1/schedule");

export const syncCalendarApi = () =>
  apiFetch<ApiCalendarEvent[]>("/api/v1/schedule/sync", { method: "POST" });

export const createCommitmentApi = (body: {
  title: string;
  direction: "made_by_me" | "owed_to_me";
  due_at?: string | null;
}) =>
  apiFetch<ApiCommitment>("/api/v1/commitments", {
    method: "POST",
    body: JSON.stringify(body),
  });

export const fetchNotificationsApi = () =>
  apiFetch<ApiNotification[]>("/api/v1/automation/notifications");

export const createReminderApi = (body: {
  title: string;
  body?: string;
  severity?: "info" | "warning" | "urgent";
}) =>
  apiFetch<ApiNotification>("/api/v1/automation/reminders", {
    method: "POST",
    body: JSON.stringify(body),
  });

export const markNotificationReadApi = (id: string) =>
  apiFetch<ApiNotification>(`/api/v1/automation/notifications/${id}/read`, {
    method: "PATCH",
  });

export const runAutomationScanApi = () =>
  apiFetch<{ created_count: number; overdue_tasks_found: number; follow_ups_found: number }>(
    "/api/v1/automation/scan",
    { method: "POST" }
  );

export const fetchReviewsApi = () =>
  apiFetch<ApiReview[]>("/api/v1/automation/reviews");

export interface ApiToolStep {
  tool: string;
  category: "READ" | "PREPARE" | "EXECUTE";
  ok: boolean;
  summary: string;
  approval_id?: string | null;
}

export interface ApiCommandResponse {
  reply: string;
  steps: ApiToolStep[];
  approval_ids: string[];
  provider: string;
  model: string;
}

export interface ApiDesktopOverview {
  agents: Array<{
    id: string;
    device_name: string;
    status: string;
    online: boolean;
    capabilities: { browser?: string; apps?: string[] };
    current_operation: string | null;
    last_seen_at: string | null;
  }>;
  recent_commands: Array<{
    id: string;
    tool_name: string;
    status: string;
    error_message: string | null;
    created_at: string;
  }>;
}

export const generateReviewApi = (review_type: "daily" | "weekly") =>
  apiFetch<ApiReview>("/api/v1/automation/reviews/generate", {
    method: "POST",
    body: JSON.stringify({ review_type }),
  });

export const sendAssistantCommandApi = (
  body: {
    instruction: string;
    history: Array<{ role: "user" | "assistant"; content: string }>;
  },
  signal?: AbortSignal
) =>
  apiFetch<ApiCommandResponse>("/api/v1/ai/command", {
    method: "POST",
    body: JSON.stringify(body),
    signal,
  });

export const fetchDesktopStatusApi = () =>
  apiFetch<ApiDesktopOverview>("/api/v1/desktop/status");

export const pairDesktopAgentApi = (device_name: string) =>
  apiFetch<{ agent_id: string; device_name: string; agent_token: string }>(
    "/api/v1/desktop/pair",
    { method: "POST", body: JSON.stringify({ device_name }) }
  );

export const cancelAllDesktopCommandsApi = () =>
  apiFetch<{ cancelled_count: number }>("/api/v1/desktop/commands/cancel-all", {
    method: "POST",
  });

export const fetchGitHubRepoApi = (owner: string, repo: string) =>
  apiFetch<{
    full_name: string;
    description: string | null;
    open_issues_count: number;
    stargazers_count: number;
    default_branch: string;
    recent_issues: Array<{ number: number; title: string; is_pr: boolean; url: string }>;
  }>(`/api/v1/integrations/github/repo?owner=${encodeURIComponent(owner)}&repo=${encodeURIComponent(repo)}`);

export const fetchWhatsAppStatusApi = () =>
  apiFetch<{ configured: boolean; phone_number_id_set: boolean; message: string }>(
    "/api/v1/integrations/whatsapp/status"
  );

// --- Smiley 2.0 Operator & Hybrid Execution API ---

export interface ApiOperatorStep {
  id: string;
  task_id: string;
  step_index: number;
  title: string;
  environment: "cloud" | "local";
  tool_name: string;
  policy_category: "READ" | "PREPARE" | "EXECUTE";
  approval_scope: "none" | "task" | "individual";
  status: string;
  error_message: string | null;
  verified: boolean;
}

export interface ApiOperatorTask {
  id: string;
  instruction: string;
  objective: string;
  status: string;
  execution_mode: "visible" | "background";
  final_report: string | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
  steps?: ApiOperatorStep[];
}

export const fetchOperatorTasksApi = () =>
  apiFetch<ApiOperatorTask[]>("/api/v1/operator/tasks");

export const fetchOperatorTaskDetailApi = (taskId: string) =>
  apiFetch<ApiOperatorTask>(`/api/v1/operator/tasks/${taskId}`);

export const createOperatorTaskApi = (body: {
  instruction: string;
  execution_mode: "visible" | "background";
  idempotency_key?: string;
}) =>
  apiFetch<ApiOperatorTask>("/api/v1/operator/tasks", {
    method: "POST",
    body: JSON.stringify(body),
  });

export const approveOperatorPlanApi = (taskId: string) =>
  apiFetch<ApiOperatorTask>(`/api/v1/operator/tasks/${taskId}/approve-plan`, {
    method: "POST",
  });

export const pauseOperatorTaskApi = (taskId: string) =>
  apiFetch<ApiOperatorTask>(`/api/v1/operator/tasks/${taskId}/pause`, {
    method: "POST",
  });

export const resumeOperatorTaskApi = (taskId: string) =>
  apiFetch<ApiOperatorTask>(`/api/v1/operator/tasks/${taskId}/resume`, {
    method: "POST",
  });

export const cancelOperatorTaskApi = (taskId: string) =>
  apiFetch<ApiOperatorTask>(`/api/v1/operator/tasks/${taskId}/cancel`, {
    method: "POST",
  });

export const updateDesktopModeApi = (body: {
  agent_id: string;
  execution_mode: "visible" | "background";
  paused: boolean;
}) =>
  apiFetch<{ agent_id: string; execution_mode: string; paused: boolean }>(
    "/api/v1/desktop/mode",
    { method: "POST", body: JSON.stringify(body) }
  );

export const indexDriveFolderApi = (body: {
  integration_id?: string | null;
  folder_id: string;
}) =>
  apiFetch<{
    folder_id: string;
    total_files: number;
    indexed_count: number;
    error_count: number;
    errors: Array<{ file_id: string; name: string; error: string }>;
  }>("/api/v1/drive/index-folder", {
    method: "POST",
    body: JSON.stringify(body),
  });

// --- Universal Integration Hub & Media ---

export interface ApiHubConnector {
  provider_id: string;
  display_name: string;
  domain: string;
  auth_type: string;
  supports_multi_account: boolean;
  status: string;
  status_message: string;
  required_scopes: string[];
  capabilities: Array<{ id: string; label: string; category: string; requires_approval: boolean }>;
  accounts: Array<{ id: string; identity: string; label: string | null; status: string; last_synced_at: string | null; error: string | null }>;
}

export const fetchHubConnectorsApi = () =>
  apiFetch<ApiHubConnector[]>("/api/v1/hub/connectors");

export const testHubConnectorApi = (providerId: string) =>
  apiFetch<{ provider_id: string; ok: boolean; detail: string }>(
    `/api/v1/hub/connectors/${providerId}/test`,
    { method: "POST" }
  );

export const searchYouTubeApi = (q: string) =>
  apiFetch<Array<{ video_id: string; title: string; channel: string; url: string }>>(
    `/api/v1/media/youtube/search?q=${encodeURIComponent(q)}`
  );

export const searchSpotifyApi = (q: string) =>
  apiFetch<Array<{ id: string; name: string; artists: string; url: string | null }>>(
    `/api/v1/media/spotify/search?q=${encodeURIComponent(q)}`
  );

export const fetchLearningQueueApi = () =>
  apiFetch<Array<{ id: string; title: string; url: string; source: string; topic?: string }>>(
    "/api/v1/media/learning-queue"
  );

export const addLearningQueueApi = (body: { title: string; url: string; source: string; topic?: string }) =>
  apiFetch<{ id: string }>("/api/v1/media/learning-queue", {
    method: "POST",
    body: JSON.stringify(body),
  });

export const removeLearningQueueApi = (id: string) =>
  apiFetch<void>(`/api/v1/media/learning-queue/${id}`, { method: "DELETE" });

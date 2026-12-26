import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  ArrowUpRight,
  CalendarClock,
  Check,
  CheckCircle2,
  Circle,
  Clock,
  Eye,
  EyeOff,
  FolderKanban,
  Mail,
  Moon,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";
import { CommandCentre } from "../components/assistant/CommandCentre";
import { PageHeader } from "../components/ui/PageHeader";
import { PreviewTag } from "../components/ui/PreviewTag";
import { useAuth } from "../context/AuthContext";
import { useWorkspace } from "../context/WorkspaceContext";
import {
  fetchAIStatus,
  fetchMessagesApi,
  fetchScheduleOverviewApi,
  generateDailyBriefingApi,
} from "../lib/api";
import type {
  ApprovalItem,
  CommitmentItem,
  CommunicationAlert,
  ProjectItem,
  ScheduleBlock,
  TaskItem,
} from "../types/workspace";

function getGreeting(): string {
  const hour = new Date().getHours();
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

const PRIORITY_STYLES: Record<string, string> = {
  urgent: "bg-crimson-tint text-crimson",
  critical: "bg-crimson-tint text-crimson",
  high: "bg-ochre-tint text-ochre",
  medium: "bg-stone text-graphite",
  low: "bg-stone text-ash",
};

const PROJECT_STATUS_STYLES: Record<string, string> = {
  active: "bg-forest-tint text-forest",
  blocked: "bg-crimson-tint text-crimson",
  on_hold: "bg-ochre-tint text-ochre",
  completed: "bg-stone text-graphite",
  archived: "bg-stone text-ash",
};

// Isolated demonstration fixtures (shown ONLY when user toggles demo layout)
const DEMO_PROJECTS: ProjectItem[] = [
  {
    id: "demo-proj-1",
    name: "Sample: Semester Research Paper",
    description: "Demonstration project entry to preview portfolio progress layout.",
    status: "active",
    priority: "high",
    progress: 60,
    targetDate: "2026-12-15",
    nextAction: "Draft methodology section",
    upcomingMilestone: "First draft review",
  },
  {
    id: "demo-proj-2",
    name: "Sample: Lab Environment Setup",
    description: "Demonstration blocked project entry.",
    status: "blocked",
    priority: "medium",
    progress: 30,
    targetDate: "2026-12-10",
    nextAction: "Confirm department access",
    blockerReason: "Waiting on external credential approval",
  },
];

const DEMO_TASKS: TaskItem[] = [
  {
    id: "demo-task-1",
    title: "Sample: Review weekly priorities and deadlines",
    projectName: "Sample: Semester Research Paper",
    status: "todo",
    priority: "high",
    dueLabel: "Today, 17:00",
    estimatedMinutes: 25,
  },
  {
    id: "demo-task-2",
    title: "Sample: Outline chapter notes",
    projectName: "Sample: Semester Research Paper",
    status: "done",
    priority: "medium",
    dueLabel: "Completed",
    estimatedMinutes: 40,
  },
];

const DEMO_SCHEDULE: ScheduleBlock[] = [
  {
    id: "demo-sch-1",
    timeRange: "09:00 – 11:00",
    title: "Sample: Deep Focus Block",
    category: "deep_work",
  },
  {
    id: "demo-sch-2",
    timeRange: "22:30 – 06:30",
    title: "Sample: Protected Sleep Window",
    category: "sleep_guard",
  },
];

const DEMO_COMMITMENTS: CommitmentItem[] = [
  {
    id: "demo-com-1",
    person: "Sample Contact",
    title: "Send updated outline",
    direction: "made_by_me",
    dueLabel: "Tomorrow",
  },
];

const DEMO_COMMS: CommunicationAlert[] = [
  {
    id: "demo-comm-1",
    sender: "Sample Sender",
    channel: "Gmail",
    subject: "Sample: Schedule confirmation",
    summary: "Demonstration message preview for M3 Gmail integration.",
    urgency: "needs_reply",
    receivedAt: "Demo",
  },
];

const DEMO_APPROVALS: ApprovalItem[] = [
  {
    id: "demo-apr-1",
    actionType: "send_email",
    title: "Sample: Send confirmation reply",
    description: "Demonstration approval item. No external action is executed.",
    targetSummary: "To: sample@example.com • Subject: Schedule confirmation",
    status: "pending",
    requestedAt: "Demo",
  },
];

export function OverviewPage() {
  const { user } = useAuth();
  const {
    projects: liveProjects,
    tasks: liveTasks,
    approvals: liveApprovals,
    isLiveBackend, connectionLabel,
    isLoading,
    toggleTaskDone,
    decideApproval,
  } = useWorkspace();

  const [showDemo, setShowDemo] = useState(false);
  const queryClient = useQueryClient();

  const aiStatusQuery = useQuery({
    queryKey: ["ai-status"],
    queryFn: fetchAIStatus,
    enabled: isLiveBackend,
    retry: false,
  });

  const liveScheduleQuery = useQuery({
    queryKey: ["schedule-overview"],
    queryFn: fetchScheduleOverviewApi,
    enabled: isLiveBackend && !showDemo,
    retry: false,
  });

  const liveMessagesQuery = useQuery({
    queryKey: ["gmail-messages", "overview"],
    queryFn: () => fetchMessagesApi({ box: "inbox" }),
    enabled: isLiveBackend && !showDemo,
    retry: false,
  });

  const briefingMutation = useMutation({
    mutationFn: generateDailyBriefingApi,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["ai-usage"] });
    },
  });

  const aiConfigured = Boolean(aiStatusQuery.data?.configured);

  const today = new Intl.DateTimeFormat("en-US", {
    weekday: "long",
    month: "long",
    day: "numeric",
    year: "numeric",
  }).format(new Date());

  const firstName = user?.email ? user.email.split("@")[0] : "there";

  // Strict data integrity: use live records only when backend is connected,
  // or isolated demo records only when explicitly toggled by the user.
  const projects = showDemo ? DEMO_PROJECTS : isLiveBackend ? liveProjects : [];
  const tasks = showDemo ? DEMO_TASKS : isLiveBackend ? liveTasks : [];
  const approvals = showDemo ? DEMO_APPROVALS : isLiveBackend ? liveApprovals : [];
  const schedule: ScheduleBlock[] = showDemo
    ? DEMO_SCHEDULE
    : (liveScheduleQuery.data?.events ?? []).slice(0, 4).map((ev) => ({
        id: ev.id,
        timeRange: new Date(ev.start_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        title: ev.title,
        category: "meeting" as const,
      }));
  const commitments: CommitmentItem[] = showDemo
    ? DEMO_COMMITMENTS
    : (liveScheduleQuery.data?.commitments ?? []).slice(0, 4).map((c) => ({
        id: c.id,
        person: c.direction === "made_by_me" ? "You" : "External",
        title: c.title,
        direction: c.direction,
        dueLabel: c.due_at ? new Date(c.due_at).toLocaleDateString() : c.status,
      }));
  const communications: CommunicationAlert[] = showDemo
    ? DEMO_COMMS
    : (liveMessagesQuery.data ?? []).slice(0, 3).map((m) => ({
        id: m.id,
        sender: m.sender_name || m.sender_email || "Unknown",
        channel: "Gmail" as const,
        subject: m.subject,
        summary: m.ai_summary || m.snippet || "",
        urgency: m.category === "urgent" ? ("urgent" as const) : ("needs_reply" as const),
        receivedAt: m.received_at ? new Date(m.received_at).toLocaleDateString() : "",
      }));

  const completedTasks = tasks.filter((t) => t.status === "done").length;
  const openTasks = tasks.filter((t) => t.status !== "done");
  const overdueTasks = tasks.filter((t) => t.isOverdue && t.status !== "done");
  const blockedProjects = projects.filter((p) => p.status === "blocked");
  const pendingApprovals = approvals.filter((a) => a.status === "pending");
  const awaitingMe = commitments.filter((c) => c.direction === "made_by_me");
  const awaitingThem = commitments.filter((c) => c.direction === "owed_to_me");

  return (
    <div className="space-y-6">
      <PageHeader
        meta={today}
        title={`${getGreeting()}, ${firstName}.`}
        subtitle={
          isLiveBackend
            ? "Connected to your workspace. Review priorities, active projects, and pending approvals."
            : "Personal operations command centre. Connect the backend or preview the layout below."
        }
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <PreviewTag
              live={isLiveBackend && !showDemo}
              label={showDemo ? "Demonstration mode" : connectionLabel}
            />
            <button
              type="button"
              onClick={() => setShowDemo((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-md border border-rule bg-surface px-2.5 py-1 text-xs font-medium text-graphite hover:bg-stone hover:text-ink transition-colors"
            >
              {showDemo ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
              <span>{showDemo ? "Hide demo data" : "Preview demo layout"}</span>
            </button>
          </div>
        }
      />

      {showDemo ? (
        <div
          role="status"
          className="rounded-md border border-ochre/30 bg-ochre-tint/70 px-4 py-2.5 text-xs text-ochre flex items-center justify-between gap-2"
        >
          <span>
            <strong>Demonstration mode active:</strong> Sample items are shown for layout review
            only and do not represent live user data.
          </span>
          <button
            type="button"
            onClick={() => setShowDemo(false)}
            className="font-medium underline shrink-0"
          >
            Exit demo
          </button>
        </div>
      ) : null}

      {/* Prominent Natural-Language & Voice Command Centre */}
      <CommandCentre aiConfigured={aiConfigured} />

      {/* Daily Briefing Band */}
      <section
        aria-label="Daily briefing"
        className="rounded-lg border border-rule bg-surface p-5 sm:p-6 shadow-[0_1px_2px_rgba(20,21,20,0.03)]"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-[0.1em] text-forest">
            <Sparkles className="h-3.5 w-3.5" />
            <span>Daily Briefing</span>
          </div>
          <div className="flex items-center gap-2">
            {isLiveBackend && aiConfigured && !showDemo ? (
              <button
                type="button"
                disabled={briefingMutation.isPending}
                onClick={() => briefingMutation.mutate()}
                className="inline-flex items-center gap-1.5 rounded-md bg-forest px-2.5 py-1 text-xs font-medium text-white hover:bg-forest-soft disabled:opacity-60 transition-colors"
              >
                <Sparkles className="h-3 w-3" />
                <span>
                  {briefingMutation.isPending ? "Generating..." : "Generate briefing"}
                </span>
              </button>
            ) : (
              <PreviewTag
                live={Boolean(briefingMutation.data)}
                label={aiConfigured ? "Ready" : "AI provider unconfigured"}
              />
            )}
          </div>
        </div>

        <p className="mt-3 text-[15px] leading-relaxed text-ink max-w-3xl">
          {isLoading ? (
            "Loading your workspace records..."
          ) : showDemo ? (
            <>
              Demonstration summary:{" "}
              <span className="tabular-nums font-medium">{openTasks.length} open tasks</span>,{" "}
              <span className="tabular-nums font-medium">{projects.length} projects</span>, and{" "}
              <span className="tabular-nums font-medium">
                {pendingApprovals.length} pending approval
              </span>
              .
            </>
          ) : briefingMutation.data ? (
            briefingMutation.data.summary
          ) : isLiveBackend ? (
            <>
              You currently have{" "}
              <span className="font-medium tabular-nums">{openTasks.length} open tasks</span>,{" "}
              <span className="font-medium tabular-nums">{projects.length} projects</span>, and{" "}
              <span className="font-medium tabular-nums">
                {pendingApprovals.length} pending approvals
              </span>
              .{" "}
              {aiConfigured
                ? 'Click "Generate briefing" to synthesize a contextual brief using your configured AI provider.'
                : "Configure Gemini Free Tier or Ollama in backend/.env (see Settings) to enable AI briefings."}
            </>
          ) : (
            "Your database backend is not currently reachable from this browser session. Start the FastAPI server on port 8000 to load your projects, tasks, and approvals, or check connection status in Settings."
          )}
        </p>

        {briefingMutation.isError ? (
          <div
            role="alert"
            className="mt-3 rounded border border-crimson/25 bg-crimson-tint px-3 py-2 text-xs text-crimson"
          >
            {briefingMutation.error instanceof Error
              ? briefingMutation.error.message
              : "Failed to generate briefing."}
          </div>
        ) : null}

        {briefingMutation.data ? (
          <div className="mt-3 text-xs text-graphite">
            <strong className="text-ink">AI Recommended Next Action:</strong>{" "}
            {briefingMutation.data.recommended_next_action}{" "}
            <span className="text-ash">
              ({briefingMutation.data.provider} / {briefingMutation.data.model})
            </span>
          </div>
        ) : null}

        {(overdueTasks.length > 0 || blockedProjects.length > 0) && (
          <div className="mt-4 flex flex-wrap gap-2.5 border-t border-rule pt-4">
            {overdueTasks.length > 0 && (
              <div className="inline-flex items-center gap-1.5 rounded border border-crimson/20 bg-crimson-tint px-2.5 py-1 text-xs font-medium text-crimson">
                <AlertTriangle className="h-3.5 w-3.5" />
                <span className="tabular-nums">{overdueTasks.length} overdue task</span>
              </div>
            )}
            {blockedProjects.length > 0 && (
              <div className="inline-flex items-center gap-1.5 rounded border border-ochre/20 bg-ochre-tint px-2.5 py-1 text-xs font-medium text-ochre">
                <Clock className="h-3.5 w-3.5" />
                <span className="tabular-nums">
                  {blockedProjects.length} blocked project ({blockedProjects[0].name})
                </span>
              </div>
            )}
          </div>
        )}
      </section>

      {/* Asymmetric Two-Column Operations Grid */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        {/* Primary Column */}
        <div className="space-y-6 xl:col-span-8">
          {/* Recommended Next Action */}
          <section
            aria-label="Recommended next action"
            className="rounded-lg border border-forest/20 bg-forest-tint/60 p-4 sm:p-5 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between"
          >
            <div>
              <div className="text-[11px] font-medium uppercase tracking-[0.1em] text-forest">
                Recommended Next Action
              </div>
              <p className="mt-1 text-sm font-medium text-ink">
                {pendingApprovals.length > 0
                  ? `Review pending approval: "${pendingApprovals[0].title}".`
                  : openTasks.length > 0
                    ? `Focus on "${openTasks[0].title}".`
                    : isLiveBackend
                      ? "Your queue is clear. Add a project or task to establish today's focus."
                      : "Verify backend connectivity in Settings to load your live workspace."}
              </p>
            </div>
            <Link
              to={
                pendingApprovals.length > 0
                  ? "/approvals"
                  : openTasks.length > 0 || isLiveBackend
                    ? "/tasks"
                    : "/settings"
              }
              className="inline-flex items-center gap-1.5 self-start sm:self-auto shrink-0 rounded-md bg-forest px-3 py-1.5 text-xs font-medium text-white hover:bg-forest-soft transition-colors"
            >
              <span>
                {pendingApprovals.length > 0
                  ? "Review approval"
                  : isLiveBackend
                    ? "Open tasks"
                    : "Check Settings"}
              </span>
              <ArrowUpRight className="h-3.5 w-3.5" />
            </Link>
          </section>

          {/* Today's Focus */}
          <section
            aria-label="Today's focus"
            className="rounded-lg border border-rule bg-surface p-5 sm:p-6"
          >
            <div className="flex items-center justify-between border-b border-rule pb-3.5">
              <div>
                <h2 className="font-editorial text-xl font-normal text-ink">Today&apos;s Focus</h2>
                <p className="text-xs text-graphite tabular-nums">
                  {tasks.length > 0
                    ? `${completedTasks} of ${tasks.length} tasks completed`
                    : "No tasks loaded"}
                </p>
              </div>
              <Link
                to="/tasks"
                className="text-xs font-medium text-forest hover:underline inline-flex items-center gap-1"
              >
                All tasks <ArrowUpRight className="h-3.5 w-3.5" />
              </Link>
            </div>

            {tasks.length === 0 ? (
              <div className="py-8 text-center space-y-2">
                <p className="text-sm text-graphite">
                  {isLiveBackend
                    ? "No tasks yet. Create your first task to start tracking daily execution."
                    : "Tasks will appear here once the backend API is connected."}
                </p>
                <Link
                  to="/tasks"
                  className="inline-flex items-center gap-1 text-xs font-medium text-forest hover:underline"
                >
                  Go to Tasks <ArrowUpRight className="h-3.5 w-3.5" />
                </Link>
              </div>
            ) : (
              <ul className="divide-y divide-rule mt-1">
                {tasks.map((task) => {
                  const isDone = task.status === "done";
                  return (
                    <li key={task.id} className="py-3.5 flex items-start justify-between gap-3">
                      <div className="flex items-start gap-3 min-w-0">
                        <button
                          type="button"
                          disabled={showDemo}
                          onClick={() => toggleTaskDone(task.id)}
                          aria-label={isDone ? `Reopen "${task.title}"` : `Complete "${task.title}"`}
                          className="mt-0.5 text-ash hover:text-forest disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-forest/40 rounded"
                        >
                          {isDone ? (
                            <CheckCircle2 className="h-4 w-4 text-forest" />
                          ) : (
                            <Circle className="h-4 w-4" />
                          )}
                        </button>
                        <div className="min-w-0">
                          <div
                            className={[
                              "text-sm font-medium leading-snug",
                              isDone ? "line-through text-ash" : "text-ink",
                            ].join(" ")}
                          >
                            {task.title}
                          </div>
                          <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-graphite">
                            {task.projectName ? <span>{task.projectName}</span> : null}
                            <span
                              className={[
                                "tabular-nums",
                                task.isOverdue && !isDone ? "text-crimson font-medium" : "",
                              ].join(" ")}
                            >
                              {task.dueLabel}
                            </span>
                            <span className="tabular-nums text-ash">
                              {task.estimatedMinutes}m est
                            </span>
                          </div>
                        </div>
                      </div>

                      <span
                        className={[
                          "shrink-0 rounded px-2 py-0.5 text-[11px] font-medium capitalize",
                          PRIORITY_STYLES[task.priority] ?? "bg-stone text-graphite",
                        ].join(" ")}
                      >
                        {task.priority}
                      </span>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>

          {/* Project Intelligence */}
          <section
            aria-label="Project intelligence"
            className="rounded-lg border border-rule bg-surface p-5 sm:p-6"
          >
            <div className="flex items-center justify-between border-b border-rule pb-3.5">
              <div>
                <h2 className="font-editorial text-xl font-normal text-ink">
                  Project Intelligence
                </h2>
                <p className="text-xs text-graphite">
                  Active objectives, milestone progress, and blockers
                </p>
              </div>
              <Link
                to="/projects"
                className="text-xs font-medium text-forest hover:underline inline-flex items-center gap-1"
              >
                Portfolio <ArrowUpRight className="h-3.5 w-3.5" />
              </Link>
            </div>

            {projects.length === 0 ? (
              <div className="py-8 text-center space-y-2">
                <FolderKanban className="h-5 w-5 text-ash mx-auto" />
                <p className="text-sm text-graphite">
                  {isLiveBackend
                    ? "No projects recorded yet. Add a project to track milestones and blockers."
                    : "Project progress will appear here once connected to the backend."}
                </p>
                <Link
                  to="/projects"
                  className="inline-flex items-center gap-1 text-xs font-medium text-forest hover:underline"
                >
                  Open Projects <ArrowUpRight className="h-3.5 w-3.5" />
                </Link>
              </div>
            ) : (
              <div className="divide-y divide-rule mt-1">
                {projects.map((project) => (
                  <div key={project.id} className="py-4 space-y-2.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2.5">
                        <span className="text-sm font-medium text-ink">{project.name}</span>
                        <span
                          className={[
                            "rounded px-2 py-0.5 text-[11px] font-medium capitalize",
                            PROJECT_STATUS_STYLES[project.status] ?? "bg-stone text-graphite",
                          ].join(" ")}
                        >
                          {project.status.replace("_", " ")}
                        </span>
                      </div>
                      <span className="text-xs text-graphite tabular-nums">
                        Target {project.targetDate} • {project.progress}%
                      </span>
                    </div>

                    <div className="h-1.5 w-full rounded-full bg-stone overflow-hidden">
                      <div
                        className={[
                          "h-full rounded-full transition-all",
                          project.status === "blocked" ? "bg-crimson" : "bg-forest",
                        ].join(" ")}
                        style={{ width: `${project.progress}%` }}
                      />
                    </div>

                    <div className="flex flex-col gap-1 text-xs text-graphite sm:flex-row sm:items-center sm:justify-between">
                      <span>
                        <strong className="font-medium text-ink">Next:</strong>{" "}
                        {project.nextAction}
                      </span>
                      {project.upcomingMilestone ? (
                        <span className="text-ash">Milestone: {project.upcomingMilestone}</span>
                      ) : null}
                    </div>

                    {project.blockerReason ? (
                      <div className="rounded border border-crimson/20 bg-crimson-tint/70 px-2.5 py-1.5 text-xs text-crimson">
                        Blocker: {project.blockerReason}
                      </div>
                    ) : null}
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>

        {/* Right Context Rail */}
        <div className="space-y-6 xl:col-span-4">
          {/* Pending Approvals */}
          <section
            aria-label="Pending approvals"
            className="rounded-lg border border-rule bg-surface p-5"
          >
            <div className="flex items-center justify-between border-b border-rule pb-3">
              <div className="flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-forest" />
                <h2 className="font-editorial text-lg font-normal text-ink">Pending Approvals</h2>
              </div>
              <Link to="/approvals" className="text-xs font-medium text-forest hover:underline">
                View all
              </Link>
            </div>

            {pendingApprovals.length === 0 ? (
              <p className="mt-4 text-xs text-graphite leading-relaxed">
                {isLiveBackend
                  ? "No external actions awaiting your permission."
                  : "Approval requests will appear here when the backend is connected. No external action executes without your approval."}
              </p>
            ) : (
              <div className="mt-3 space-y-3">
                {pendingApprovals.map((item) => (
                  <div
                    key={item.id}
                    className="rounded-md border border-rule bg-paper p-3.5 space-y-2.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[10.5px] font-medium uppercase tracking-[0.08em] text-ochre">
                        {item.actionType.replace("_", " ")}
                      </span>
                      <span className="text-[11px] text-ash">{item.requestedAt}</span>
                    </div>
                    <div className="text-sm font-medium text-ink leading-snug">{item.title}</div>
                    <p className="text-xs text-graphite leading-relaxed">{item.description}</p>
                    <div className="rounded bg-stone/70 px-2 py-1 font-mono text-[11px] text-graphite truncate">
                      {item.targetSummary}
                    </div>
                    <div className="flex items-center gap-2 pt-1">
                      <button
                        type="button"
                        disabled={showDemo}
                        onClick={() => decideApproval(item.id, "approved")}
                        className="flex-1 inline-flex items-center justify-center gap-1 rounded bg-forest px-2.5 py-1.5 text-xs font-medium text-white hover:bg-forest-soft disabled:opacity-50 transition-colors"
                      >
                        <Check className="h-3.5 w-3.5" /> Approve
                      </button>
                      <button
                        type="button"
                        disabled={showDemo}
                        onClick={() => decideApproval(item.id, "rejected")}
                        className="flex-1 inline-flex items-center justify-center gap-1 rounded border border-rule bg-surface px-2.5 py-1.5 text-xs font-medium text-crimson hover:bg-crimson-tint disabled:opacity-50 transition-colors"
                      >
                        <X className="h-3.5 w-3.5" /> Reject
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* Schedule & Commitments */}
          <section
            aria-label="Schedule and commitments"
            className="rounded-lg border border-rule bg-surface p-5 space-y-4"
          >
            <div className="flex items-center justify-between border-b border-rule pb-3">
              <div className="flex items-center gap-2">
                <CalendarClock className="h-4 w-4 text-forest" />
                <h2 className="font-editorial text-lg font-normal text-ink">
                  Schedule &amp; Commitments
                </h2>
              </div>
              <PreviewTag live={isLiveBackend && !showDemo} label={showDemo ? "Demo" : connectionLabel} />
            </div>

            {schedule.length === 0 && commitments.length === 0 ? (
              <div className="space-y-2 text-xs text-graphite">
                <p>
                  {isLiveBackend
                    ? "No upcoming calendar events or commitments synced yet."
                    : "Start the backend and connect Google Calendar in Settings."}
                </p>
                <Link
                  to="/schedule"
                  className="inline-flex items-center gap-1 font-medium text-forest hover:underline"
                >
                  Open Schedule <ArrowUpRight className="h-3.5 w-3.5" />
                </Link>
              </div>
            ) : (
              <>
                <ul className="space-y-2.5">
                  {schedule.map((block) => (
                    <li key={block.id} className="text-xs">
                      <div className="flex items-start justify-between gap-2">
                        <span className="font-mono text-[11px] text-ash shrink-0 tabular-nums">
                          {block.timeRange}
                        </span>
                        <span className="text-right font-medium text-ink flex items-center gap-1">
                          {block.category === "sleep_guard" ? (
                            <Moon className="h-3 w-3 text-forest shrink-0" />
                          ) : null}
                          {block.title}
                        </span>
                      </div>
                    </li>
                  ))}
                </ul>
                <div className="border-t border-rule pt-3 text-xs space-y-1.5">
                  <div className="font-medium text-ink">
                    Waiting on me ({awaitingMe.length}) • Waiting on others ({awaitingThem.length})
                  </div>
                  {awaitingMe.map((c) => (
                    <div key={c.id} className="flex justify-between gap-2 text-graphite">
                      <span className="truncate">
                        {c.person} — {c.title}
                      </span>
                      <span className="shrink-0 text-ash">{c.dueLabel}</span>
                    </div>
                  ))}
                </div>
              </>
            )}
          </section>

          {/* Communications Alerts */}
          <section
            aria-label="Communications alerts"
            className="rounded-lg border border-rule bg-surface p-5"
          >
            <div className="flex items-center justify-between border-b border-rule pb-3">
              <div className="flex items-center gap-2">
                <Mail className="h-4 w-4 text-forest" />
                <h2 className="font-editorial text-lg font-normal text-ink">Communications</h2>
              </div>
              <PreviewTag live={isLiveBackend && !showDemo} label={showDemo ? "Demo" : connectionLabel} />
            </div>

            {communications.length === 0 ? (
              <div className="mt-3 space-y-2 text-xs text-graphite">
                <p>
                  {isLiveBackend
                    ? "No synced Gmail messages yet. Sync your inbox in Communications."
                    : "Start the backend and connect Gmail in Settings."}
                </p>
                <Link
                  to="/communications"
                  className="inline-flex items-center gap-1 font-medium text-forest hover:underline"
                >
                  Open Communications <ArrowUpRight className="h-3.5 w-3.5" />
                </Link>
              </div>
            ) : (
              <ul className="divide-y divide-rule mt-1">
                {communications.map((msg) => (
                  <li key={msg.id} className="py-3 space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-medium text-ink">{msg.sender}</span>
                      <span className="rounded px-1.5 py-0.5 text-[10.5px] font-medium bg-ochre-tint text-ochre">
                        {msg.channel}
                      </span>
                    </div>
                    <div className="text-xs font-medium text-graphite">{msg.subject}</div>
                    <p className="text-xs text-ash leading-relaxed">{msg.summary}</p>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}

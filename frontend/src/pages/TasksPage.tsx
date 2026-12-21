import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Circle, Plus, Search, Sparkles, Trash2, X } from "lucide-react";
import { PageHeader } from "../components/ui/PageHeader";
import { PreviewTag } from "../components/ui/PreviewTag";
import { useWorkspace } from "../context/WorkspaceContext";
import { fetchAIStatus, parseNaturalLanguageTaskApi, type ApiParsedTask } from "../lib/api";
import type { TaskItem } from "../types/workspace";

const PRIORITY_STYLES: Record<TaskItem["priority"], string> = {
  urgent: "bg-crimson-tint text-crimson",
  high: "bg-ochre-tint text-ochre",
  medium: "bg-stone text-graphite",
  low: "bg-stone text-ash",
};

export function TasksPage() {
  const { tasks, projects, toggleTaskDone, addTask, deleteTask, isLiveBackend, isLoading } =
    useWorkspace();
  const [filter, setFilter] = useState<"open" | "overdue" | "done" | "all">("open");
  const [query, setQuery] = useState("");
  const [showForm, setShowForm] = useState(false);

  const [title, setTitle] = useState("");
  const [priority, setPriority] = useState<TaskItem["priority"]>("medium");
  const [dueAtLocal, setDueAtLocal] = useState("");
  const [estimatedMinutes, setEstimatedMinutes] = useState(30);
  const [projectId, setProjectId] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [busyTaskId, setBusyTaskId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const queryClient = useQueryClient();
  const [nlInput, setNlInput] = useState("");
  const [parsedProposal, setParsedProposal] = useState<ApiParsedTask | null>(null);
  const [savingProposal, setSavingProposal] = useState(false);

  const aiStatusQuery = useQuery({
    queryKey: ["ai-status"],
    queryFn: fetchAIStatus,
    enabled: isLiveBackend,
    retry: false,
  });

  const parseMutation = useMutation({
    mutationFn: parseNaturalLanguageTaskApi,
    onSuccess: (data) => {
      setParsedProposal(data);
      void queryClient.invalidateQueries({ queryKey: ["ai-usage"] });
    },
  });

  const aiConfigured = Boolean(aiStatusQuery.data?.configured);

  const handleConfirmProposal = async () => {
    if (!parsedProposal) return;
    setActionError(null);
    setSavingProposal(true);
    try {
      await addTask({
        title: parsedProposal.title,
        priority: parsedProposal.priority,
        dueAt: parsedProposal.due_at,
        estimatedMinutes: parsedProposal.estimated_minutes ?? 30,
        projectId: parsedProposal.project_id ?? undefined,
      });
      setParsedProposal(null);
      setNlInput("");
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to save proposed task.");
    } finally {
      setSavingProposal(false);
    }
  };

  const filtered = tasks.filter((t) => {
    const matchesSearch =
      !query.trim() ||
      t.title.toLowerCase().includes(query.toLowerCase()) ||
      (t.projectName ?? "").toLowerCase().includes(query.toLowerCase());
    if (!matchesSearch) return false;
    if (filter === "open") return t.status !== "done";
    if (filter === "overdue") return Boolean(t.isOverdue) && t.status !== "done";
    if (filter === "done") return t.status === "done";
    return true;
  });

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    if (!title.trim()) {
      setFormError("Task title is required.");
      return;
    }
    if (estimatedMinutes < 5) {
      setFormError("Estimated duration should be at least 5 minutes.");
      return;
    }

    let dueAtIso: string | null = null;
    if (dueAtLocal.trim()) {
      const parsed = new Date(dueAtLocal);
      if (Number.isNaN(parsed.getTime())) {
        setFormError("Please enter a valid due date and time.");
        return;
      }
      dueAtIso = parsed.toISOString();
    }

    setSubmitting(true);
    try {
      await addTask({
        title: title.trim(),
        priority,
        dueAt: dueAtIso,
        estimatedMinutes,
        projectId: projectId || undefined,
      });
      setTitle("");
      setPriority("medium");
      setDueAtLocal("");
      setEstimatedMinutes(30);
      setProjectId("");
      setShowForm(false);
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Failed to save task.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleToggle = async (taskId: string) => {
    setActionError(null);
    setBusyTaskId(taskId);
    try {
      await toggleTaskDone(taskId);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to update task.");
    } finally {
      setBusyTaskId(null);
    }
  };

  const handleDelete = async (taskId: string) => {
    setActionError(null);
    setBusyTaskId(taskId);
    try {
      await deleteTask(taskId);
      setConfirmDeleteId(null);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to delete task.");
    } finally {
      setBusyTaskId(null);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        meta="Execution"
        title="Tasks"
        subtitle="Prioritised action items, deadlines, and estimated vs. actual time."
        actions={
          <div className="flex items-center gap-2">
            <PreviewTag live={isLiveBackend} label="Backend offline" />
            <button
              type="button"
              onClick={() => setShowForm((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-md bg-forest px-3 py-1.5 text-xs font-medium text-white hover:bg-forest-soft transition-colors"
            >
              {showForm ? <X className="h-3.5 w-3.5" /> : <Plus className="h-3.5 w-3.5" />}
              <span>{showForm ? "Cancel" : "Add task"}</span>
            </button>
          </div>
        }
      />

      {actionError ? (
        <div
          role="alert"
          className="rounded-md border border-crimson/25 bg-crimson-tint px-4 py-2.5 text-xs text-crimson"
        >
          {actionError}
        </div>
      ) : null}

      {isLiveBackend ? (
        <section
          aria-label="Natural language task creation"
          className="rounded-lg border border-rule bg-surface p-4 space-y-3"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs font-medium text-ink">
              <Sparkles className="h-3.5 w-3.5 text-forest" />
              <span>AI Quick Add</span>
            </div>
            <span className="text-[11px] text-ash">
              {aiConfigured
                ? `Using ${aiStatusQuery.data?.provider} (${aiStatusQuery.data?.model})`
                : "AI provider not configured — enable Gemini Free Tier or Ollama in backend/.env"}
            </span>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (nlInput.trim() && aiConfigured) {
                parseMutation.mutate(nlInput.trim());
              }
            }}
            className="flex flex-col gap-2 sm:flex-row"
          >
            <input
              type="text"
              value={nlInput}
              disabled={!aiConfigured || parseMutation.isPending}
              onChange={(e) => setNlInput(e.target.value)}
              placeholder='e.g., "Finish thesis outline by Friday 5pm, 45 mins, high priority"'
              className="flex-1 rounded-md border border-rule bg-paper px-3 py-1.5 text-xs text-ink placeholder:text-ash focus:border-forest focus:bg-surface focus:outline-none disabled:opacity-60"
            />
            <button
              type="submit"
              disabled={!aiConfigured || !nlInput.trim() || parseMutation.isPending}
              className="rounded-md bg-forest px-3 py-1.5 text-xs font-medium text-white hover:bg-forest-soft disabled:opacity-50 transition-colors shrink-0"
            >
              {parseMutation.isPending ? "Parsing..." : "Parse with AI"}
            </button>
          </form>

          {parseMutation.isError ? (
            <div role="alert" className="text-xs text-crimson">
              {parseMutation.error instanceof Error
                ? parseMutation.error.message
                : "Failed to parse instruction."}
            </div>
          ) : null}

          {parsedProposal ? (
            <div className="rounded-md border border-forest/25 bg-forest-tint/50 p-3.5 space-y-2 text-xs">
              <div className="font-medium text-ink">
                Proposed Task: {parsedProposal.title}
              </div>
              <div className="flex flex-wrap gap-3 text-graphite">
                <span>Priority: <strong className="capitalize">{parsedProposal.priority}</strong></span>
                {parsedProposal.project_name ? (
                  <span>Project: <strong>{parsedProposal.project_name}</strong></span>
                ) : null}
                {parsedProposal.estimated_minutes ? (
                  <span className="tabular-nums">Est: {parsedProposal.estimated_minutes}m</span>
                ) : null}
                {parsedProposal.due_at ? (
                  <span className="tabular-nums">Due: {new Date(parsedProposal.due_at).toLocaleString()}</span>
                ) : null}
              </div>
              <p className="text-ash">{parsedProposal.reasoning}</p>
              <div className="flex items-center gap-2 pt-1">
                <button
                  type="button"
                  disabled={savingProposal}
                  onClick={() => void handleConfirmProposal()}
                  className="rounded bg-forest px-3 py-1 font-medium text-white hover:bg-forest-soft disabled:opacity-50"
                >
                  {savingProposal ? "Saving..." : "Confirm & save task"}
                </button>
                <button
                  type="button"
                  onClick={() => setParsedProposal(null)}
                  className="rounded border border-rule bg-surface px-3 py-1 font-medium text-graphite hover:text-ink"
                >
                  Discard
                </button>
              </div>
            </div>
          ) : null}
        </section>
      ) : null}

      {showForm ? (
        <form
          onSubmit={handleSubmit}
          className="rounded-lg border border-rule bg-surface p-5 space-y-4"
          noValidate
        >
          <div className="text-sm font-medium text-ink">New Task</div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <label htmlFor="task-title" className="block text-xs font-medium text-graphite mb-1">
                Task title *
              </label>
              <input
                id="task-title"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g., Finalize thesis literature review table"
                className="w-full rounded-md border border-rule bg-paper px-3 py-2 text-sm text-ink focus:border-forest focus:bg-surface focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="task-project" className="block text-xs font-medium text-graphite mb-1">
                Project
              </label>
              <select
                id="task-project"
                value={projectId}
                onChange={(e) => setProjectId(e.target.value)}
                className="w-full rounded-md border border-rule bg-paper px-3 py-2 text-sm text-ink focus:border-forest focus:bg-surface focus:outline-none"
              >
                <option value="">No project</option>
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="task-priority" className="block text-xs font-medium text-graphite mb-1">
                Priority
              </label>
              <select
                id="task-priority"
                value={priority}
                onChange={(e) => setPriority(e.target.value as TaskItem["priority"])}
                className="w-full rounded-md border border-rule bg-paper px-3 py-2 text-sm text-ink focus:border-forest focus:bg-surface focus:outline-none"
              >
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="urgent">Urgent</option>
              </select>
            </div>
            <div>
              <label htmlFor="task-due" className="block text-xs font-medium text-graphite mb-1">
                Due date &amp; time (optional)
              </label>
              <input
                id="task-due"
                type="datetime-local"
                value={dueAtLocal}
                onChange={(e) => setDueAtLocal(e.target.value)}
                className="w-full rounded-md border border-rule bg-paper px-3 py-2 text-sm text-ink focus:border-forest focus:bg-surface focus:outline-none tabular-nums"
              />
            </div>
            <div>
              <label htmlFor="task-est" className="block text-xs font-medium text-graphite mb-1">
                Estimated minutes
              </label>
              <input
                id="task-est"
                type="number"
                min={5}
                value={estimatedMinutes}
                onChange={(e) => setEstimatedMinutes(Number(e.target.value))}
                className="w-full rounded-md border border-rule bg-paper px-3 py-2 text-sm text-ink focus:border-forest focus:bg-surface focus:outline-none tabular-nums"
              />
            </div>
          </div>
          {formError ? (
            <div role="alert" className="text-xs text-crimson">
              {formError}
            </div>
          ) : null}
          <div className="flex justify-end">
            <button
              type="submit"
              disabled={submitting}
              className="rounded-md bg-forest px-4 py-2 text-xs font-medium text-white hover:bg-forest-soft disabled:opacity-60 transition-colors"
            >
              {submitting ? "Saving..." : "Save task"}
            </button>
          </div>
        </form>
      ) : null}

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between border-b border-rule pb-3">
        <div className="flex flex-wrap gap-1.5">
          {(["open", "overdue", "done", "all"] as const).map((tab) => (
            <button
              key={tab}
              type="button"
              onClick={() => setFilter(tab)}
              className={[
                "rounded px-2.5 py-1 text-xs font-medium capitalize transition-colors",
                filter === tab
                  ? "bg-ink text-white"
                  : "text-graphite hover:bg-stone hover:text-ink",
              ].join(" ")}
            >
              {tab}
            </button>
          ))}
        </div>
        <div className="relative w-full sm:w-64">
          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-ash" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter tasks..."
            aria-label="Filter tasks"
            className="w-full rounded-md border border-rule bg-surface pl-8 pr-3 py-1.5 text-xs text-ink placeholder:text-ash focus:border-forest focus:outline-none"
          />
        </div>
      </div>

      {isLoading ? (
        <div className="rounded-lg border border-rule bg-surface p-8 text-center text-sm text-graphite">
          Loading tasks...
        </div>
      ) : filtered.length === 0 ? (
        <div className="rounded-lg border border-rule bg-surface p-8 text-center text-sm text-graphite">
          {isLiveBackend
            ? "No tasks match the current view."
            : "Backend is offline. Start FastAPI on port 8000 to view and manage your tasks."}
        </div>
      ) : (
        <ul className="divide-y divide-rule rounded-lg border border-rule bg-surface">
          {filtered.map((task) => {
            const isDone = task.status === "done";
            const isBusy = busyTaskId === task.id;
            const isConfirming = confirmDeleteId === task.id;

            return (
              <li key={task.id} className="p-4 sm:px-5 space-y-2.5">
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-start gap-3 min-w-0">
                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() => void handleToggle(task.id)}
                      aria-label={isDone ? `Reopen "${task.title}"` : `Complete "${task.title}"`}
                      className="mt-0.5 text-ash hover:text-forest disabled:opacity-50 focus:outline-none"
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
                          "text-sm font-medium",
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
                          Est {task.estimatedMinutes}m
                          {task.actualMinutes !== undefined
                            ? ` • Actual ${task.actualMinutes}m`
                            : ""}
                        </span>
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    <span
                      className={[
                        "rounded px-2 py-0.5 text-[11px] font-medium capitalize",
                        PRIORITY_STYLES[task.priority],
                      ].join(" ")}
                    >
                      {task.priority}
                    </span>
                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() =>
                        setConfirmDeleteId(isConfirming ? null : task.id)
                      }
                      aria-label={`Delete "${task.title}"`}
                      className="rounded p-1 text-ash hover:bg-crimson-tint hover:text-crimson disabled:opacity-50 transition-colors"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>

                {isConfirming ? (
                  <div className="flex items-center justify-between gap-3 rounded border border-crimson/25 bg-crimson-tint/60 px-3 py-2 text-xs">
                    <span className="text-crimson font-medium">
                      Delete this task permanently?
                    </span>
                    <div className="flex items-center gap-2 shrink-0">
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void handleDelete(task.id)}
                        className="rounded bg-crimson px-2.5 py-1 font-medium text-white hover:opacity-90 disabled:opacity-50"
                      >
                        {isBusy ? "Deleting..." : "Confirm delete"}
                      </button>
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => setConfirmDeleteId(null)}
                        className="rounded border border-rule bg-surface px-2.5 py-1 font-medium text-graphite hover:text-ink"
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                ) : null}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

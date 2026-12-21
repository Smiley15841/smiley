import { useState, type FormEvent } from "react";
import { AlertCircle, Pencil, Plus, Trash2, X } from "lucide-react";
import { PageHeader } from "../components/ui/PageHeader";
import { PreviewTag } from "../components/ui/PreviewTag";
import { useWorkspace } from "../context/WorkspaceContext";
import type { ProjectItem, ProjectStatus } from "../types/workspace";

const STATUS_BADGE: Record<ProjectStatus, string> = {
  active: "bg-forest-tint text-forest",
  blocked: "bg-crimson-tint text-crimson",
  on_hold: "bg-ochre-tint text-ochre",
  completed: "bg-stone text-graphite",
  archived: "bg-stone text-ash",
};

export function ProjectsPage() {
  const {
    projects,
    addProject,
    updateProject,
    deleteProject,
    isLiveBackend,
    isLoading,
  } = useWorkspace();
  const [filter, setFilter] = useState<"all" | ProjectStatus>("all");
  const [showForm, setShowForm] = useState(false);

  // Create form state
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [priority, setPriority] = useState<ProjectItem["priority"]>("medium");
  const [targetDate, setTargetDate] = useState("");
  const [nextAction, setNextAction] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  // Edit form state
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editName, setEditName] = useState("");
  const [editDescription, setEditDescription] = useState("");
  const [editStatus, setEditStatus] = useState<ProjectStatus>("active");
  const [editPriority, setEditPriority] = useState<ProjectItem["priority"]>("medium");
  const [editProgress, setEditProgress] = useState(0);
  const [editTargetDate, setEditTargetDate] = useState("");
  const [editNextAction, setEditNextAction] = useState("");
  const [editBlocker, setEditBlocker] = useState("");
  const [editError, setEditError] = useState<string | null>(null);
  const [savingEdit, setSavingEdit] = useState(false);

  // Delete confirmation state
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const filtered =
    filter === "all" ? projects : projects.filter((p) => p.status === filter);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    if (!name.trim()) {
      setFormError("Project name is required.");
      return;
    }
    if (!nextAction.trim()) {
      setFormError("Please specify the next practical action.");
      return;
    }
    setSubmitting(true);
    try {
      await addProject({
        name: name.trim(),
        description: description.trim() || "No description provided.",
        priority,
        targetDate: targetDate || "TBD",
        nextAction: nextAction.trim(),
      });
      setName("");
      setDescription("");
      setPriority("medium");
      setTargetDate("");
      setNextAction("");
      setShowForm(false);
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Failed to create project.");
    } finally {
      setSubmitting(false);
    }
  };

  const startEditing = (project: ProjectItem) => {
    setEditingId(project.id);
    setEditName(project.name);
    setEditDescription(project.description);
    setEditStatus(project.status);
    setEditPriority(project.priority);
    setEditProgress(project.progress);
    setEditTargetDate(project.targetDate !== "TBD" ? project.targetDate : "");
    setEditNextAction(project.nextAction);
    setEditBlocker(project.blockerReason ?? "");
    setEditError(null);
    setConfirmDeleteId(null);
  };

  const handleSaveEdit = async (e: FormEvent) => {
    e.preventDefault();
    if (!editingId) return;
    setEditError(null);

    if (!editName.trim()) {
      setEditError("Project name is required.");
      return;
    }
    if (editProgress < 0 || editProgress > 100) {
      setEditError("Progress must be between 0 and 100.");
      return;
    }

    setSavingEdit(true);
    try {
      await updateProject(editingId, {
        name: editName.trim(),
        description: editDescription.trim(),
        status: editStatus,
        priority: editPriority,
        progress: editProgress,
        targetDate: editTargetDate || null,
        nextAction: editNextAction.trim(),
        blockerReason: editBlocker.trim() || null,
      });
      setEditingId(null);
    } catch (err) {
      setEditError(err instanceof Error ? err.message : "Failed to update project.");
    } finally {
      setSavingEdit(false);
    }
  };

  const handleDelete = async (projectId: string) => {
    setActionError(null);
    setDeletingId(projectId);
    try {
      await deleteProject(projectId);
      setConfirmDeleteId(null);
      if (editingId === projectId) setEditingId(null);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to delete project.");
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        meta="Portfolio"
        title="Projects"
        subtitle="Track objectives, milestone progress, blockers, and the next practical action."
        actions={
          <div className="flex items-center gap-2">
            <PreviewTag live={isLiveBackend} label="Backend offline" />
            <button
              type="button"
              onClick={() => setShowForm((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-md bg-forest px-3 py-1.5 text-xs font-medium text-white hover:bg-forest-soft transition-colors"
            >
              {showForm ? <X className="h-3.5 w-3.5" /> : <Plus className="h-3.5 w-3.5" />}
              <span>{showForm ? "Cancel" : "New project"}</span>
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

      {showForm ? (
        <form
          onSubmit={handleSubmit}
          className="rounded-lg border border-rule bg-surface p-5 space-y-4"
          noValidate
        >
          <div className="text-sm font-medium text-ink">Add Project</div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="proj-name" className="block text-xs font-medium text-graphite mb-1">
                Project name *
              </label>
              <input
                id="proj-name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g., Research Paper Submission"
                className="w-full rounded-md border border-rule bg-paper px-3 py-2 text-sm text-ink focus:border-forest focus:bg-surface focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="proj-next" className="block text-xs font-medium text-graphite mb-1">
                Next practical action *
              </label>
              <input
                id="proj-next"
                value={nextAction}
                onChange={(e) => setNextAction(e.target.value)}
                placeholder="e.g., Draft abstract and outline figures"
                className="w-full rounded-md border border-rule bg-paper px-3 py-2 text-sm text-ink focus:border-forest focus:bg-surface focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="proj-priority" className="block text-xs font-medium text-graphite mb-1">
                Priority
              </label>
              <select
                id="proj-priority"
                value={priority}
                onChange={(e) => setPriority(e.target.value as ProjectItem["priority"])}
                className="w-full rounded-md border border-rule bg-paper px-3 py-2 text-sm text-ink focus:border-forest focus:bg-surface focus:outline-none"
              >
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="critical">Critical</option>
              </select>
            </div>
            <div>
              <label htmlFor="proj-date" className="block text-xs font-medium text-graphite mb-1">
                Target date
              </label>
              <input
                id="proj-date"
                type="date"
                value={targetDate}
                onChange={(e) => setTargetDate(e.target.value)}
                className="w-full rounded-md border border-rule bg-paper px-3 py-2 text-sm text-ink focus:border-forest focus:bg-surface focus:outline-none"
              />
            </div>
          </div>
          <div>
            <label htmlFor="proj-desc" className="block text-xs font-medium text-graphite mb-1">
              Objective / notes
            </label>
            <textarea
              id="proj-desc"
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="w-full rounded-md border border-rule bg-paper px-3 py-2 text-sm text-ink focus:border-forest focus:bg-surface focus:outline-none"
            />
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
              {submitting ? "Creating..." : "Create project"}
            </button>
          </div>
        </form>
      ) : null}

      <div className="flex flex-wrap gap-1.5 border-b border-rule pb-3">
        {(["all", "active", "blocked", "on_hold", "completed"] as const).map((tab) => (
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
            {tab.replace("_", " ")}
          </button>
        ))}
      </div>

      {isLoading ? (
        <div className="rounded-lg border border-rule bg-surface p-8 text-center text-sm text-graphite">
          Loading projects...
        </div>
      ) : filtered.length === 0 ? (
        <div className="rounded-lg border border-rule bg-surface p-8 text-center text-sm text-graphite">
          {isLiveBackend
            ? "No projects match this filter."
            : "Backend is offline. Start FastAPI on port 8000 to view and manage your projects."}
        </div>
      ) : (
        <div className="divide-y divide-rule rounded-lg border border-rule bg-surface">
          {filtered.map((project) => {
            const isEditing = editingId === project.id;
            const isConfirmingDelete = confirmDeleteId === project.id;
            const isDeleting = deletingId === project.id;

            return (
              <article key={project.id} className="p-5 sm:p-6 space-y-3">
                {isEditing ? (
                  <form onSubmit={handleSaveEdit} className="space-y-4" noValidate>
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-medium uppercase tracking-[0.08em] text-forest">
                        Edit Project
                      </span>
                      <button
                        type="button"
                        onClick={() => setEditingId(null)}
                        className="text-xs text-graphite hover:text-ink"
                      >
                        Cancel
                      </button>
                    </div>
                    <div className="grid gap-3 sm:grid-cols-2">
                      <div>
                        <label
                          htmlFor={`edit-name-${project.id}`}
                          className="block text-xs font-medium text-graphite mb-1"
                        >
                          Name *
                        </label>
                        <input
                          id={`edit-name-${project.id}`}
                          value={editName}
                          onChange={(e) => setEditName(e.target.value)}
                          className="w-full rounded-md border border-rule bg-paper px-3 py-1.5 text-sm text-ink focus:border-forest focus:bg-surface focus:outline-none"
                        />
                      </div>
                      <div>
                        <label
                          htmlFor={`edit-next-${project.id}`}
                          className="block text-xs font-medium text-graphite mb-1"
                        >
                          Next practical action
                        </label>
                        <input
                          id={`edit-next-${project.id}`}
                          value={editNextAction}
                          onChange={(e) => setEditNextAction(e.target.value)}
                          className="w-full rounded-md border border-rule bg-paper px-3 py-1.5 text-sm text-ink focus:border-forest focus:bg-surface focus:outline-none"
                        />
                      </div>
                      <div>
                        <label
                          htmlFor={`edit-status-${project.id}`}
                          className="block text-xs font-medium text-graphite mb-1"
                        >
                          Status
                        </label>
                        <select
                          id={`edit-status-${project.id}`}
                          value={editStatus}
                          onChange={(e) => setEditStatus(e.target.value as ProjectStatus)}
                          className="w-full rounded-md border border-rule bg-paper px-3 py-1.5 text-sm text-ink focus:border-forest focus:bg-surface focus:outline-none"
                        >
                          <option value="active">Active</option>
                          <option value="on_hold">On hold</option>
                          <option value="blocked">Blocked</option>
                          <option value="completed">Completed</option>
                          <option value="archived">Archived</option>
                        </select>
                      </div>
                      <div>
                        <label
                          htmlFor={`edit-priority-${project.id}`}
                          className="block text-xs font-medium text-graphite mb-1"
                        >
                          Priority
                        </label>
                        <select
                          id={`edit-priority-${project.id}`}
                          value={editPriority}
                          onChange={(e) =>
                            setEditPriority(e.target.value as ProjectItem["priority"])
                          }
                          className="w-full rounded-md border border-rule bg-paper px-3 py-1.5 text-sm text-ink focus:border-forest focus:bg-surface focus:outline-none"
                        >
                          <option value="low">Low</option>
                          <option value="medium">Medium</option>
                          <option value="high">High</option>
                          <option value="critical">Critical</option>
                        </select>
                      </div>
                      <div>
                        <label
                          htmlFor={`edit-progress-${project.id}`}
                          className="block text-xs font-medium text-graphite mb-1"
                        >
                          Progress (0–100%)
                        </label>
                        <input
                          id={`edit-progress-${project.id}`}
                          type="number"
                          min={0}
                          max={100}
                          value={editProgress}
                          onChange={(e) => setEditProgress(Number(e.target.value))}
                          className="w-full rounded-md border border-rule bg-paper px-3 py-1.5 text-sm text-ink focus:border-forest focus:bg-surface focus:outline-none tabular-nums"
                        />
                      </div>
                      <div>
                        <label
                          htmlFor={`edit-date-${project.id}`}
                          className="block text-xs font-medium text-graphite mb-1"
                        >
                          Target date
                        </label>
                        <input
                          id={`edit-date-${project.id}`}
                          type="date"
                          value={editTargetDate}
                          onChange={(e) => setEditTargetDate(e.target.value)}
                          className="w-full rounded-md border border-rule bg-paper px-3 py-1.5 text-sm text-ink focus:border-forest focus:bg-surface focus:outline-none"
                        />
                      </div>
                      <div className="sm:col-span-2">
                        <label
                          htmlFor={`edit-blocker-${project.id}`}
                          className="block text-xs font-medium text-graphite mb-1"
                        >
                          Blocker reason (if blocked)
                        </label>
                        <input
                          id={`edit-blocker-${project.id}`}
                          value={editBlocker}
                          onChange={(e) => setEditBlocker(e.target.value)}
                          placeholder="Leave empty if unblocked"
                          className="w-full rounded-md border border-rule bg-paper px-3 py-1.5 text-sm text-ink focus:border-forest focus:bg-surface focus:outline-none"
                        />
                      </div>
                      <div className="sm:col-span-2">
                        <label
                          htmlFor={`edit-desc-${project.id}`}
                          className="block text-xs font-medium text-graphite mb-1"
                        >
                          Description
                        </label>
                        <textarea
                          id={`edit-desc-${project.id}`}
                          rows={2}
                          value={editDescription}
                          onChange={(e) => setEditDescription(e.target.value)}
                          className="w-full rounded-md border border-rule bg-paper px-3 py-1.5 text-sm text-ink focus:border-forest focus:bg-surface focus:outline-none"
                        />
                      </div>
                    </div>
                    {editError ? (
                      <div role="alert" className="text-xs text-crimson">
                        {editError}
                      </div>
                    ) : null}
                    <div className="flex justify-end gap-2">
                      <button
                        type="button"
                        onClick={() => setEditingId(null)}
                        className="rounded-md border border-rule bg-surface px-3 py-1.5 text-xs font-medium text-graphite hover:text-ink"
                      >
                        Cancel
                      </button>
                      <button
                        type="submit"
                        disabled={savingEdit}
                        className="rounded-md bg-forest px-3.5 py-1.5 text-xs font-medium text-white hover:bg-forest-soft disabled:opacity-60"
                      >
                        {savingEdit ? "Saving..." : "Save changes"}
                      </button>
                    </div>
                  </form>
                ) : (
                  <>
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <div className="flex flex-wrap items-center gap-2.5">
                          <h2 className="font-editorial text-xl font-normal text-ink">
                            {project.name}
                          </h2>
                          <span
                            className={[
                              "rounded px-2 py-0.5 text-[11px] font-medium capitalize",
                              STATUS_BADGE[project.status],
                            ].join(" ")}
                          >
                            {project.status.replace("_", " ")}
                          </span>
                          <span className="rounded bg-stone px-2 py-0.5 text-[11px] font-medium capitalize text-graphite">
                            {project.priority}
                          </span>
                        </div>
                        <p className="mt-1 text-sm text-graphite">{project.description}</p>
                      </div>

                      <div className="flex items-start gap-3">
                        <div className="text-right text-xs text-graphite tabular-nums">
                          <div>Target: {project.targetDate}</div>
                          <div className="mt-0.5 font-medium text-ink">
                            {project.progress}% complete
                          </div>
                        </div>
                        <div className="flex items-center gap-1">
                          <button
                            type="button"
                            onClick={() => startEditing(project)}
                            aria-label={`Edit "${project.name}"`}
                            className="rounded p-1.5 text-ash hover:bg-stone hover:text-ink transition-colors"
                          >
                            <Pencil className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              setConfirmDeleteId(isConfirmingDelete ? null : project.id)
                            }
                            aria-label={`Delete "${project.name}"`}
                            className="rounded p-1.5 text-ash hover:bg-crimson-tint hover:text-crimson transition-colors"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </div>
                    </div>

                    <div className="h-1.5 w-full rounded-full bg-stone overflow-hidden">
                      <div
                        className={[
                          "h-full rounded-full",
                          project.status === "blocked" ? "bg-crimson" : "bg-forest",
                        ].join(" ")}
                        style={{ width: `${project.progress}%` }}
                      />
                    </div>

                    <div className="flex flex-col gap-1 text-xs text-graphite sm:flex-row sm:items-center sm:justify-between">
                      <span>
                        <strong className="font-medium text-ink">Next action:</strong>{" "}
                        {project.nextAction}
                      </span>
                      {project.upcomingMilestone ? (
                        <span className="text-ash">
                          Upcoming milestone: {project.upcomingMilestone}
                        </span>
                      ) : null}
                    </div>

                    {project.blockerReason ? (
                      <div className="flex items-center gap-2 rounded border border-crimson/20 bg-crimson-tint/70 px-3 py-2 text-xs text-crimson">
                        <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                        <span>Blocker: {project.blockerReason}</span>
                      </div>
                    ) : null}

                    {isConfirmingDelete ? (
                      <div className="flex items-center justify-between gap-3 rounded border border-crimson/25 bg-crimson-tint/60 px-3 py-2 text-xs">
                        <span className="text-crimson font-medium">
                          Delete &ldquo;{project.name}&rdquo;? Linked tasks will remain unlinked.
                        </span>
                        <div className="flex items-center gap-2 shrink-0">
                          <button
                            type="button"
                            disabled={isDeleting}
                            onClick={() => void handleDelete(project.id)}
                            className="rounded bg-crimson px-2.5 py-1 font-medium text-white hover:opacity-90 disabled:opacity-50"
                          >
                            {isDeleting ? "Deleting..." : "Confirm delete"}
                          </button>
                          <button
                            type="button"
                            disabled={isDeleting}
                            onClick={() => setConfirmDeleteId(null)}
                            className="rounded border border-rule bg-surface px-2.5 py-1 font-medium text-graphite hover:text-ink"
                          >
                            Cancel
                          </button>
                        </div>
                      </div>
                    ) : null}
                  </>
                )}
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}

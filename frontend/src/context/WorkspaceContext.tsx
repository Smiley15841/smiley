import { createContext, useContext, useEffect, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "./AuthContext";
import {
  createProjectApi,
  createTaskApi,
  decideApprovalApi,
  deleteProjectApi,
  deleteTaskApi,
  fetchActivityLogs,
  fetchApprovals,
  fetchProjects,
  fetchTasks,
  ApiError,
  isTransientError,
  retryTransient,
  updateProjectApi,
  updateTaskApi,
  type ApiActivityLog,
  type ApiApproval,
  type ApiProject,
  type ApiTask,
} from "../lib/api";
import { useBackendHealth } from "../lib/backendStatus";
import type {
  ActivityEntry,
  ApprovalItem,
  CommitmentItem,
  CommunicationAlert,
  ProjectItem,
  ScheduleBlock,
  TaskItem,
} from "../types/workspace";

interface WorkspaceContextValue {
  projects: ProjectItem[];
  tasks: TaskItem[];
  schedule: ScheduleBlock[];
  commitments: CommitmentItem[];
  communications: CommunicationAlert[];
  approvals: ApprovalItem[];
  activities: ActivityEntry[];
  pendingApprovalsCount: number;
  isLiveBackend: boolean;
  /** Why live data is not showing, e.g. "Backend offline" or "Sign-in rejected". */
  connectionLabel: string;
  isLoading: boolean;
  toggleTaskDone: (taskId: string) => Promise<void>;
  addTask: (input: {
    title: string;
    priority: TaskItem["priority"];
    dueAt?: string | null;
    estimatedMinutes: number;
    projectId?: string;
  }) => Promise<void>;
  deleteTask: (taskId: string) => Promise<void>;
  addProject: (input: {
    name: string;
    description: string;
    priority: ProjectItem["priority"];
    targetDate: string;
    nextAction: string;
  }) => Promise<void>;
  updateProject: (
    projectId: string,
    updates: {
      name?: string;
      description?: string;
      status?: ProjectItem["status"];
      priority?: ProjectItem["priority"];
      progress?: number;
      targetDate?: string | null;
      nextAction?: string;
      blockerReason?: string | null;
    }
  ) => Promise<void>;
  deleteProject: (projectId: string) => Promise<void>;
  decideApproval: (
    approvalId: string,
    decision: "approved" | "rejected",
    note?: string
  ) => Promise<void>;
}

// Retry cold starts, and keep polling a query that is still failing for a transient reason.
const recovery = {
  retry: retryTransient,
  refetchInterval: (q: { state: { status: string; error: unknown } }) =>
    q.state.status === "error" && isTransientError(q.state.error) ? 15_000 : (false as const),
};

function mapProject(p: ApiProject): ProjectItem {
  return {
    id: p.id,
    name: p.name,
    description: p.description ?? "",
    status: p.status,
    priority: p.priority,
    progress: p.progress,
    targetDate: p.target_date ?? "TBD",
    nextAction: p.next_action ?? "No next action set",
    blockerReason: p.blocker_reason ?? undefined,
  };
}

function mapTask(t: ApiTask, projectMap: Map<string, string>): TaskItem {
  const dueDate = t.due_at ? new Date(t.due_at) : null;
  const isOverdue = Boolean(dueDate && dueDate.getTime() < Date.now() && t.status !== "done");
  const dueLabel = dueDate
    ? dueDate.toLocaleString(undefined, {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "No due date";

  return {
    id: t.id,
    title: t.title,
    projectId: t.project_id ?? undefined,
    projectName: t.project_id ? projectMap.get(t.project_id) : undefined,
    status: t.status,
    priority: t.priority,
    dueLabel,
    isOverdue,
    estimatedMinutes: t.estimated_minutes ?? 30,
    actualMinutes: t.actual_minutes ?? undefined,
  };
}

function mapApproval(a: ApiApproval): ApprovalItem {
  const status: ApprovalItem["status"] =
    a.status === "executed"
      ? "executed"
      : a.status === "approved"
        ? "approved"
        : a.status === "rejected"
          ? "rejected"
          : "pending";
  return {
    id: a.id,
    actionType: (a.action_type as ApprovalItem["actionType"]) || "send_email",
    title: a.title,
    description: a.description ?? "",
    targetSummary: JSON.stringify(a.payload),
    status,
    requestedAt: new Date(a.created_at).toLocaleString(),
    decisionNote: a.decision_note ?? undefined,
    decidedAt: a.decided_at ? new Date(a.decided_at).toLocaleString() : undefined,
  };
}

function mapActivity(entry: ApiActivityLog): ActivityEntry {
  const actor: ActivityEntry["actor"] =
    entry.actor === "smiley" || entry.actor === "system" ? entry.actor : "user";
  const detailText =
    typeof entry.details?.title === "string"
      ? entry.details.title
      : typeof entry.details?.name === "string"
        ? entry.details.name
        : JSON.stringify(entry.details);
  return {
    id: entry.id,
    actor,
    action: entry.action,
    entityType: entry.entity_type,
    detail: detailText,
    timestamp: new Date(entry.created_at).toLocaleString(),
  };
}

const WorkspaceContext = createContext<WorkspaceContextValue | undefined>(undefined);

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const { session } = useAuth();
  const queryClient = useQueryClient();
  const enabled = Boolean(session);

  const projectsQuery = useQuery({
    queryKey: ["projects"],
    queryFn: fetchProjects,
    enabled,
    ...recovery,
  });

  const tasksQuery = useQuery({
    queryKey: ["tasks"],
    queryFn: fetchTasks,
    enabled,
    ...recovery,
  });

  const approvalsQuery = useQuery({
    queryKey: ["approvals"],
    queryFn: fetchApprovals,
    enabled,
    ...recovery,
  });

  const activityQuery = useQuery({
    queryKey: ["activity"],
    queryFn: () => fetchActivityLogs(50),
    enabled,
    ...recovery,
  });

  const isLiveBackend =
    projectsQuery.isSuccess && tasksQuery.isSuccess && approvalsQuery.isSuccess;

  const isLoading =
    enabled &&
    (projectsQuery.isLoading || tasksQuery.isLoading || approvalsQuery.isLoading);

  const { state: connection } = useBackendHealth();

  // When the API comes back, reload whatever failed while it was away.
  useEffect(() => {
    if (connection === "online") {
      void queryClient.refetchQueries({ predicate: (q) => q.state.status === "error" });
    }
  }, [connection, queryClient]);

  // A healthy /health with failing data is not "offline": say what actually failed.
  const dataError = projectsQuery.error ?? tasksQuery.error ?? approvalsQuery.error;
  let connectionLabel = "Connecting";
  if (connection === "offline") connectionLabel = "Backend offline";
  else if (connection === "reconnecting") connectionLabel = "Reconnecting";
  else if (connection === "online" && dataError instanceof ApiError) {
    connectionLabel =
      dataError.status === 401 || dataError.status === 403
        ? "Sign-in rejected by API"
        : `API error ${dataError.status}`;
  } else if (connection === "online" && dataError) connectionLabel = "Data request failed";

  const projects: ProjectItem[] = isLiveBackend ? projectsQuery.data.map(mapProject) : [];
  const projectMap = new Map(projects.map((p) => [p.id, p.name]));

  const tasks: TaskItem[] = isLiveBackend
    ? tasksQuery.data.map((t) => mapTask(t, projectMap))
    : [];

  const approvals: ApprovalItem[] = isLiveBackend
    ? approvalsQuery.data.map(mapApproval)
    : [];

  const activities: ActivityEntry[] =
    isLiveBackend && activityQuery.isSuccess
      ? activityQuery.data.map(mapActivity)
      : [];

  const invalidateAll = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["projects"] }),
      queryClient.invalidateQueries({ queryKey: ["tasks"] }),
      queryClient.invalidateQueries({ queryKey: ["approvals"] }),
      queryClient.invalidateQueries({ queryKey: ["activity"] }),
    ]);
  };

  const toggleTaskMutation = useMutation({
    mutationFn: ({ id, nextStatus }: { id: string; nextStatus: ApiTask["status"] }) =>
      updateTaskApi(id, { status: nextStatus }),
    onSuccess: invalidateAll,
  });

  const createTaskMutation = useMutation({
    mutationFn: createTaskApi,
    onSuccess: invalidateAll,
  });

  const deleteTaskMutation = useMutation({
    mutationFn: deleteTaskApi,
    onSuccess: invalidateAll,
  });

  const createProjectMutation = useMutation({
    mutationFn: createProjectApi,
    onSuccess: invalidateAll,
  });

  const updateProjectMutation = useMutation({
    mutationFn: ({
      id,
      body,
    }: {
      id: string;
      body: Parameters<typeof updateProjectApi>[1];
    }) => updateProjectApi(id, body),
    onSuccess: invalidateAll,
  });

  const deleteProjectMutation = useMutation({
    mutationFn: deleteProjectApi,
    onSuccess: invalidateAll,
  });

  const decideApprovalMutation = useMutation({
    mutationFn: ({
      id,
      decision,
      note,
    }: {
      id: string;
      decision: "approved" | "rejected";
      note?: string;
    }) => decideApprovalApi(id, decision, note),
    onSuccess: invalidateAll,
  });

  const ensureLive = () => {
    if (!isLiveBackend) {
      throw new Error(`Cannot save changes: ${connectionLabel}.`);
    }
  };

  const toggleTaskDone = async (taskId: string) => {
    ensureLive();
    const target = tasks.find((t) => t.id === taskId);
    if (!target) return;
    const nextStatus = target.status === "done" ? "todo" : "done";
    await toggleTaskMutation.mutateAsync({ id: taskId, nextStatus });
  };

  const addTask: WorkspaceContextValue["addTask"] = async (input) => {
    ensureLive();
    await createTaskMutation.mutateAsync({
      title: input.title,
      priority: input.priority,
      due_at: input.dueAt ?? null,
      estimated_minutes: input.estimatedMinutes,
      project_id: input.projectId || null,
    });
  };

  const deleteTask = async (taskId: string) => {
    ensureLive();
    await deleteTaskMutation.mutateAsync(taskId);
  };

  const addProject: WorkspaceContextValue["addProject"] = async (input) => {
    ensureLive();
    await createProjectMutation.mutateAsync({
      name: input.name,
      description: input.description,
      priority: input.priority,
      target_date: input.targetDate && input.targetDate !== "TBD" ? input.targetDate : null,
      next_action: input.nextAction,
    });
  };

  const updateProject: WorkspaceContextValue["updateProject"] = async (projectId, updates) => {
    ensureLive();
    await updateProjectMutation.mutateAsync({
      id: projectId,
      body: {
        name: updates.name,
        description: updates.description,
        status: updates.status,
        priority: updates.priority,
        progress: updates.progress,
        target_date: updates.targetDate,
        next_action: updates.nextAction,
        blocker_reason: updates.blockerReason,
      },
    });
  };

  const deleteProject = async (projectId: string) => {
    ensureLive();
    await deleteProjectMutation.mutateAsync(projectId);
  };

  const decideApproval = async (
    approvalId: string,
    decision: "approved" | "rejected",
    note?: string
  ) => {
    ensureLive();
    await decideApprovalMutation.mutateAsync({ id: approvalId, decision, note });
  };

  return (
    <WorkspaceContext.Provider
      value={{
        projects,
        tasks,
        schedule: [],
        commitments: [],
        communications: [],
        approvals,
        activities,
        pendingApprovalsCount: isLiveBackend
          ? approvals.filter((a) => a.status === "pending").length
          : 0,
        isLiveBackend,
        connectionLabel,
        isLoading,
        toggleTaskDone,
        addTask,
        deleteTask,
        addProject,
        updateProject,
        deleteProject,
        decideApproval,
      }}
    >
      {children}
    </WorkspaceContext.Provider>
  );
}

export function useWorkspace() {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) {
    throw new Error("useWorkspace must be used within a WorkspaceProvider");
  }
  return ctx;
}

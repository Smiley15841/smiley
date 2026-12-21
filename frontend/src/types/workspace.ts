export type ProjectStatus = "active" | "on_hold" | "blocked" | "completed" | "archived";
export type PriorityLevel = "low" | "medium" | "high" | "critical" | "urgent";

export interface ProjectItem {
  id: string;
  name: string;
  description: string;
  status: ProjectStatus;
  priority: "low" | "medium" | "high" | "critical";
  progress: number;
  targetDate: string;
  nextAction: string;
  blockerReason?: string;
  upcomingMilestone?: string;
}

export type TaskStatus = "todo" | "in_progress" | "blocked" | "done" | "cancelled";

export interface TaskItem {
  id: string;
  title: string;
  projectId?: string;
  projectName?: string;
  status: TaskStatus;
  priority: "low" | "medium" | "high" | "urgent";
  dueLabel: string;
  isOverdue?: boolean;
  estimatedMinutes: number;
  actualMinutes?: number;
}

export interface ScheduleBlock {
  id: string;
  timeRange: string;
  title: string;
  category: "deep_work" | "meeting" | "personal" | "sleep_guard";
  conflictNote?: string;
}

export interface CommitmentItem {
  id: string;
  person: string;
  title: string;
  direction: "made_by_me" | "owed_to_me";
  dueLabel: string;
  isOverdue?: boolean;
}

export interface CommunicationAlert {
  id: string;
  sender: string;
  channel: "Gmail" | "Draft";
  subject: string;
  summary: string;
  urgency: "urgent" | "needs_reply" | "fyi";
  receivedAt: string;
}

export type ApprovalStatus = "pending" | "approved" | "rejected" | "executed";

export interface ApprovalItem {
  id: string;
  actionType: "send_email" | "schedule_change" | "accept_invite" | "delete_record";
  title: string;
  description: string;
  targetSummary: string;
  status: ApprovalStatus;
  requestedAt: string;
  decisionNote?: string;
  decidedAt?: string;
}

export interface ActivityEntry {
  id: string;
  actor: "user" | "smiley" | "system";
  action: string;
  entityType: string;
  detail: string;
  timestamp: string;
}

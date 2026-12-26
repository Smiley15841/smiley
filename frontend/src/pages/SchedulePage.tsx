import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowUpRight,
  BarChart3,
  CalendarClock,
  Plus,
  RefreshCw,
  Sparkles,
} from "lucide-react";
import { PageHeader } from "../components/ui/PageHeader";
import { PreviewTag } from "../components/ui/PreviewTag";
import { useWorkspace } from "../context/WorkspaceContext";
import {
  createCommitmentApi,
  fetchGoogleStatus,
  fetchProductivityAnalyticsApi,
  fetchScheduleOverviewApi,
  optimizeScheduleApi,
  proposeCalendarEventApi,
  syncCalendarApi,
} from "../lib/api";

export function SchedulePage() {
  const { isLiveBackend, connectionLabel } = useWorkspace();
  const queryClient = useQueryClient();
  const [comTitle, setComTitle] = useState("");
  const [comDirection, setComDirection] = useState<"made_by_me" | "owed_to_me">("made_by_me");
  const [comError, setComError] = useState<string | null>(null);
  const [syncError, setSyncError] = useState<string | null>(null);

  const [evTitle, setEvTitle] = useState("");
  const [evStart, setEvStart] = useState("");
  const [evEnd, setEvEnd] = useState("");
  const [evNotice, setEvNotice] = useState<string | null>(null);

  const googleQuery = useQuery({
    queryKey: ["google-status"],
    queryFn: fetchGoogleStatus,
    enabled: isLiveBackend,
    retry: false,
  });

  const scheduleQuery = useQuery({
    queryKey: ["schedule-overview"],
    queryFn: fetchScheduleOverviewApi,
    enabled: isLiveBackend,
    retry: false,
  });

  const analyticsQuery = useQuery({
    queryKey: ["productivity-analytics"],
    queryFn: fetchProductivityAnalyticsApi,
    enabled: isLiveBackend,
    retry: false,
  });

  const syncMutation = useMutation({
    mutationFn: syncCalendarApi,
    onSuccess: () => {
      setSyncError(null);
      void queryClient.invalidateQueries({ queryKey: ["schedule-overview"] });
      void queryClient.invalidateQueries({ queryKey: ["activity"] });
    },
    onError: (err) => {
      setSyncError(err instanceof Error ? err.message : "Failed to sync Google Calendar.");
    },
  });

  const optimizeMutation = useMutation({
    mutationFn: optimizeScheduleApi,
  });

  const proposeEventMutation = useMutation({
    mutationFn: proposeCalendarEventApi,
    onSuccess: () => {
      setEvTitle("");
      setEvStart("");
      setEvEnd("");
      setEvNotice("Calendar event queued in Approvals for your confirmation.");
      void queryClient.invalidateQueries({ queryKey: ["approvals"] });
    },
  });

  const createComMutation = useMutation({
    mutationFn: createCommitmentApi,
    onSuccess: () => {
      setComTitle("");
      setComError(null);
      void queryClient.invalidateQueries({ queryKey: ["schedule-overview"] });
      void queryClient.invalidateQueries({ queryKey: ["activity"] });
    },
    onError: (err) => {
      setComError(err instanceof Error ? err.message : "Failed to save commitment.");
    },
  });

  const connected = Boolean(googleQuery.data?.connected);
  const events = scheduleQuery.data?.events ?? [];
  const conflicts = scheduleQuery.data?.conflicts ?? [];
  const commitments = scheduleQuery.data?.commitments ?? [];
  const awaitingMe = commitments.filter((c) => c.direction === "made_by_me");
  const awaitingThem = commitments.filter((c) => c.direction === "owed_to_me");

  const handleAddCommitment = (e: FormEvent) => {
    e.preventDefault();
    setComError(null);
    if (!comTitle.trim()) {
      setComError("Commitment description is required.");
      return;
    }
    createComMutation.mutate({ title: comTitle.trim(), direction: comDirection });
  };

  const handleProposeEvent = (e: FormEvent) => {
    e.preventDefault();
    if (!evTitle.trim() || !evStart || !evEnd) return;
    proposeEventMutation.mutate({
      action: "create",
      title: evTitle.trim(),
      start_at: new Date(evStart).toISOString(),
      end_at: new Date(evEnd).toISOString(),
    });
  };

  return (
    <div className="space-y-6">
      <PageHeader
        meta="Time & Commitments"
        title="Schedule & Analytics"
        subtitle="Google Calendar events, conflict detection, schedule optimisation, and commitments."
        actions={
          <div className="flex items-center gap-2">
            <PreviewTag live={connected} label={isLiveBackend ? "Google disconnected" : connectionLabel} />
            {connected ? (
              <button
                type="button"
                disabled={syncMutation.isPending}
                onClick={() => syncMutation.mutate()}
                className="inline-flex items-center gap-1.5 rounded-md bg-forest px-3 py-1.5 text-xs font-medium text-white hover:bg-forest-soft disabled:opacity-60 transition-colors"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${syncMutation.isPending ? "animate-spin" : ""}`} />
                <span>{syncMutation.isPending ? "Syncing..." : "Sync Calendar"}</span>
              </button>
            ) : null}
          </div>
        }
      />

      {syncError ? (
        <div role="alert" className="rounded-md border border-crimson/25 bg-crimson-tint px-4 py-2.5 text-xs text-crimson">
          {syncError}
        </div>
      ) : null}

      {evNotice ? (
        <div role="status" className="rounded-md border border-forest/25 bg-forest-tint px-4 py-2.5 text-xs text-forest flex items-center justify-between">
          <span>{evNotice}</span>
          <Link to="/approvals" className="font-medium underline">Review in Approvals</Link>
        </div>
      ) : null}

      {conflicts.length > 0 ? (
        <div className="rounded-md border border-ochre/30 bg-ochre-tint/70 p-4 space-y-1">
          <div className="flex items-center gap-2 text-xs font-medium text-ochre">
            <AlertTriangle className="h-4 w-4" />
            <span>{conflicts.length} Schedule conflict(s) detected</span>
          </div>
          {conflicts.map((c, idx) => (
            <div key={idx} className="text-xs text-ink">
              <strong>{c.event_a_title}</strong> overlaps with <strong>{c.event_b_title}</strong> (
              {new Date(c.overlap_start).toLocaleString()})
            </div>
          ))}
        </div>
      ) : null}

      {/* M6 Productivity Analytics & Schedule Optimiser */}
      {isLiveBackend ? (
        <div className="grid gap-6 lg:grid-cols-12">
          <section className="lg:col-span-5 rounded-lg border border-rule bg-surface p-5 space-y-3">
            <div className="flex items-center justify-between border-b border-rule pb-2.5">
              <div className="flex items-center gap-2 text-sm font-medium text-ink">
                <BarChart3 className="h-4 w-4 text-forest" />
                <span>Productivity Analytics</span>
              </div>
              <span className="rounded bg-forest-tint px-2 py-0.5 text-[11px] font-medium capitalize text-forest">
                {analyticsQuery.data?.workload_status ?? "loading"}
              </span>
            </div>
            {analyticsQuery.data ? (
              <div className="grid grid-cols-2 gap-3 text-xs">
                <div className="rounded border border-rule bg-paper p-3">
                  <div className="text-ash">Completion rate</div>
                  <div className="mt-1 text-lg font-medium text-ink tabular-nums">
                    {analyticsQuery.data.completion_rate_pct}%
                  </div>
                </div>
                <div className="rounded border border-rule bg-paper p-3">
                  <div className="text-ash">Completed / Total</div>
                  <div className="mt-1 text-lg font-medium text-ink tabular-nums">
                    {analyticsQuery.data.completed_tasks} / {analyticsQuery.data.total_tasks}
                  </div>
                </div>
                <div className="rounded border border-rule bg-paper p-3">
                  <div className="text-ash">Overdue tasks</div>
                  <div className="mt-1 text-lg font-medium text-crimson tabular-nums">
                    {analyticsQuery.data.overdue_tasks}
                  </div>
                </div>
                <div className="rounded border border-rule bg-paper p-3">
                  <div className="text-ash">Workload</div>
                  <div className="mt-1 text-sm font-medium capitalize text-ink">
                    {analyticsQuery.data.workload_status}
                  </div>
                </div>
              </div>
            ) : null}
          </section>

          <section className="lg:col-span-7 rounded-lg border border-rule bg-surface p-5 space-y-3">
            <div className="flex items-center justify-between border-b border-rule pb-2.5">
              <div className="flex items-center gap-2 text-sm font-medium text-ink">
                <Sparkles className="h-4 w-4 text-forest" />
                <span>Schedule Optimiser</span>
              </div>
              <button
                type="button"
                disabled={optimizeMutation.isPending}
                onClick={() => optimizeMutation.mutate()}
                className="rounded-md bg-forest px-3 py-1 text-xs font-medium text-white hover:bg-forest-soft disabled:opacity-50"
              >
                {optimizeMutation.isPending ? "Optimising..." : "Suggest time blocks"}
              </button>
            </div>
            {optimizeMutation.data ? (
              <div className="space-y-2 text-xs">
                <div className="text-ash">
                  Protected sleep window: {optimizeMutation.data.sleep_window_protected}
                </div>
                {optimizeMutation.data.recommended_slots.length === 0 ? (
                  <p className="text-graphite">No open tasks to schedule.</p>
                ) : (
                  <ul className="divide-y divide-rule">
                    {optimizeMutation.data.recommended_slots.map((slot) => (
                      <li key={slot.task_id} className="py-2 flex justify-between gap-2">
                        <span className="font-medium text-ink">{slot.task_title}</span>
                        <span className="font-mono text-[11px] text-graphite tabular-nums">
                          {new Date(slot.suggested_start).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                          {" – "}
                          {new Date(slot.suggested_end).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            ) : (
              <p className="text-xs text-graphite">
                Click &ldquo;Suggest time blocks&rdquo; to place open tasks around your calendar events and sleep window.
              </p>
            )}
          </section>
        </div>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-12">
        <section className="lg:col-span-7 rounded-lg border border-rule bg-surface p-5 sm:p-6 space-y-4">
          <div className="flex items-center gap-2 border-b border-rule pb-3">
            <CalendarClock className="h-4 w-4 text-forest" />
            <h2 className="font-editorial text-xl font-normal text-ink">Upcoming Events</h2>
          </div>

          {isLiveBackend && connected ? (
            <form onSubmit={handleProposeEvent} className="rounded border border-rule bg-paper p-3 space-y-2">
              <div className="text-xs font-medium text-ink">Propose New Calendar Event (Requires Approval)</div>
              <div className="grid gap-2 sm:grid-cols-3">
                <input
                  value={evTitle}
                  onChange={(e) => setEvTitle(e.target.value)}
                  placeholder="Event title"
                  className="rounded border border-rule bg-surface px-2.5 py-1.5 text-xs"
                />
                <input
                  type="datetime-local"
                  value={evStart}
                  onChange={(e) => setEvStart(e.target.value)}
                  className="rounded border border-rule bg-surface px-2 py-1.5 text-xs"
                />
                <input
                  type="datetime-local"
                  value={evEnd}
                  onChange={(e) => setEvEnd(e.target.value)}
                  className="rounded border border-rule bg-surface px-2 py-1.5 text-xs"
                />
              </div>
              <button
                type="submit"
                disabled={proposeEventMutation.isPending || !evTitle.trim() || !evStart || !evEnd}
                className="rounded bg-forest px-3 py-1 text-xs font-medium text-white hover:bg-forest-soft disabled:opacity-50"
              >
                Queue event for approval
              </button>
            </form>
          ) : null}

          {!isLiveBackend ? (
            <p className="text-xs text-graphite">
              Start the FastAPI backend to sync Google Calendar events.
            </p>
          ) : !connected && events.length === 0 ? (
            <div className="space-y-2 text-xs text-graphite">
              <p>Connect your Google account in Settings to sync upcoming calendar events.</p>
              <Link to="/settings" className="inline-flex items-center gap-1 font-medium text-forest hover:underline">
                Go to Settings <ArrowUpRight className="h-3.5 w-3.5" />
              </Link>
            </div>
          ) : events.length === 0 ? (
            <p className="text-xs text-graphite">
              No upcoming events synced yet. Click &ldquo;Sync Calendar&rdquo; above.
            </p>
          ) : (
            <ul className="divide-y divide-rule">
              {events.map((ev) => (
                <li key={ev.id} className="py-3 flex items-start justify-between gap-3 text-xs">
                  <div>
                    <div className="text-sm font-medium text-ink">{ev.title}</div>
                    {ev.location ? <div className="text-ash mt-0.5">{ev.location}</div> : null}
                  </div>
                  <div className="text-right font-mono text-[11px] text-graphite tabular-nums shrink-0">
                    <div>{new Date(ev.start_at).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })}</div>
                    <div className="text-ash">→ {new Date(ev.end_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</div>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="lg:col-span-5 rounded-lg border border-rule bg-surface p-5 sm:p-6 space-y-5">
          <h2 className="font-editorial text-xl font-normal text-ink border-b border-rule pb-3">
            Commitments Ledger
          </h2>

          {isLiveBackend ? (
            <form onSubmit={handleAddCommitment} className="space-y-2" noValidate>
              <div className="flex gap-2">
                <input
                  value={comTitle}
                  onChange={(e) => setComTitle(e.target.value)}
                  placeholder="Add commitment..."
                  className="flex-1 rounded-md border border-rule bg-paper px-3 py-1.5 text-xs text-ink focus:border-forest focus:bg-surface focus:outline-none"
                />
                <select
                  value={comDirection}
                  onChange={(e) => setComDirection(e.target.value as "made_by_me" | "owed_to_me")}
                  className="rounded-md border border-rule bg-paper px-2 py-1.5 text-xs text-ink focus:border-forest focus:outline-none"
                >
                  <option value="made_by_me">I owe</option>
                  <option value="owed_to_me">Owed to me</option>
                </select>
                <button
                  type="submit"
                  disabled={createComMutation.isPending}
                  className="rounded-md bg-forest px-2.5 py-1.5 text-xs font-medium text-white hover:bg-forest-soft disabled:opacity-50"
                >
                  <Plus className="h-3.5 w-3.5" />
                </button>
              </div>
              {comError ? <div className="text-xs text-crimson">{comError}</div> : null}
            </form>
          ) : null}

          <div className="space-y-2">
            <div className="text-[11px] font-medium uppercase tracking-[0.08em] text-ash">
              Waiting on me ({awaitingMe.length})
            </div>
            {awaitingMe.length === 0 ? (
              <p className="text-xs text-graphite">None recorded.</p>
            ) : (
              <ul className="space-y-1.5">
                {awaitingMe.map((c) => (
                  <li key={c.id} className="rounded border border-rule bg-paper p-2.5 text-xs text-ink">
                    {c.title}
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="space-y-2">
            <div className="text-[11px] font-medium uppercase tracking-[0.08em] text-ash">
              People I&apos;m waiting on ({awaitingThem.length})
            </div>
            {awaitingThem.length === 0 ? (
              <p className="text-xs text-graphite">None recorded.</p>
            ) : (
              <ul className="space-y-1.5">
                {awaitingThem.map((c) => (
                  <li key={c.id} className="rounded border border-rule bg-paper p-2.5 text-xs text-ink">
                    {c.title}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}

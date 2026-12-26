import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, Check, FileText, History, Plus, RefreshCw } from "lucide-react";
import { PageHeader } from "../components/ui/PageHeader";
import { PreviewTag } from "../components/ui/PreviewTag";
import { useWorkspace } from "../context/WorkspaceContext";
import {
  createReminderApi,
  fetchNotificationsApi,
  fetchReviewsApi,
  generateReviewApi,
  markNotificationReadApi,
  runAutomationScanApi,
} from "../lib/api";

export function ActivityPage() {
  const { activities, isLiveBackend, connectionLabel } = useWorkspace();
  const queryClient = useQueryClient();
  const [remTitle, setRemTitle] = useState("");
  const [remError, setRemError] = useState<string | null>(null);

  const notificationsQuery = useQuery({
    queryKey: ["notifications"],
    queryFn: fetchNotificationsApi,
    enabled: isLiveBackend,
    retry: false,
  });

  const reviewsQuery = useQuery({
    queryKey: ["reviews"],
    queryFn: fetchReviewsApi,
    enabled: isLiveBackend,
    retry: false,
  });

  const scanMutation = useMutation({
    mutationFn: runAutomationScanApi,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["notifications"] });
      void queryClient.invalidateQueries({ queryKey: ["activity"] });
    },
  });

  const readMutation = useMutation({
    mutationFn: markNotificationReadApi,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
  });

  const reminderMutation = useMutation({
    mutationFn: createReminderApi,
    onSuccess: () => {
      setRemTitle("");
      setRemError(null);
      void queryClient.invalidateQueries({ queryKey: ["notifications"] });
      void queryClient.invalidateQueries({ queryKey: ["activity"] });
    },
  });

  const reviewMutation = useMutation({
    mutationFn: generateReviewApi,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["reviews"] });
      void queryClient.invalidateQueries({ queryKey: ["activity"] });
    },
  });

  const handleAddReminder = (e: FormEvent) => {
    e.preventDefault();
    if (!remTitle.trim()) {
      setRemError("Reminder title is required.");
      return;
    }
    reminderMutation.mutate({ title: remTitle.trim(), severity: "info" });
  };

  const notifications = notificationsQuery.data ?? [];
  const reviews = reviewsQuery.data ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        meta="Automation & Audit"
        title="Activity, Reminders & Reviews"
        subtitle="Notifications, overdue/follow-up scans, periodic reviews, and chronological audit trail."
        actions={
          <div className="flex items-center gap-2">
            <PreviewTag live={isLiveBackend} label={connectionLabel} />
            {isLiveBackend ? (
              <button
                type="button"
                disabled={scanMutation.isPending}
                onClick={() => scanMutation.mutate()}
                className="inline-flex items-center gap-1.5 rounded-md bg-forest px-3 py-1.5 text-xs font-medium text-white hover:bg-forest-soft disabled:opacity-50"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${scanMutation.isPending ? "animate-spin" : ""}`} />
                <span>{scanMutation.isPending ? "Scanning..." : "Scan follow-ups"}</span>
              </button>
            ) : null}
          </div>
        }
      />

      {isLiveBackend ? (
        <div className="grid gap-6 lg:grid-cols-12">
          <section className="lg:col-span-6 rounded-lg border border-rule bg-surface p-5 space-y-4">
            <div className="flex items-center justify-between border-b border-rule pb-3">
              <div className="flex items-center gap-2">
                <Bell className="h-4 w-4 text-forest" />
                <h2 className="font-editorial text-lg font-normal text-ink">
                  Notifications &amp; Reminders
                </h2>
              </div>
              <span className="text-xs text-ash tabular-nums">
                {notifications.filter((n) => !n.is_read).length} unread
              </span>
            </div>

            <form onSubmit={handleAddReminder} className="flex gap-2" noValidate>
              <input
                value={remTitle}
                onChange={(e) => setRemTitle(e.target.value)}
                placeholder="Add reminder..."
                className="flex-1 rounded-md border border-rule bg-paper px-3 py-1.5 text-xs text-ink focus:border-forest focus:bg-surface focus:outline-none"
              />
              <button
                type="submit"
                disabled={reminderMutation.isPending}
                className="inline-flex items-center gap-1 rounded-md bg-forest px-3 py-1.5 text-xs font-medium text-white hover:bg-forest-soft disabled:opacity-50"
              >
                <Plus className="h-3.5 w-3.5" /> Add
              </button>
            </form>
            {remError ? <div className="text-xs text-crimson">{remError}</div> : null}

            {notifications.length === 0 ? (
              <p className="text-xs text-graphite">
                No notifications. Click &ldquo;Scan follow-ups&rdquo; to check for overdue tasks or open commitments.
              </p>
            ) : (
              <ul className="divide-y divide-rule">
                {notifications.map((n) => (
                  <li key={n.id} className="py-2.5 flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className={`text-xs font-medium ${n.is_read ? "text-ash" : "text-ink"}`}>
                        {n.title}
                      </div>
                      {n.body ? <p className="text-[11px] text-graphite mt-0.5">{n.body}</p> : null}
                    </div>
                    {!n.is_read ? (
                      <button
                        type="button"
                        onClick={() => readMutation.mutate(n.id)}
                        className="shrink-0 rounded border border-rule bg-paper px-2 py-0.5 text-[11px] text-graphite hover:text-ink inline-flex items-center gap-1"
                      >
                        <Check className="h-3 w-3" /> Read
                      </button>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="lg:col-span-6 rounded-lg border border-rule bg-surface p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-rule pb-3">
              <div className="flex items-center gap-2">
                <FileText className="h-4 w-4 text-forest" />
                <h2 className="font-editorial text-lg font-normal text-ink">
                  Daily &amp; Weekly Reviews
                </h2>
              </div>
              <div className="flex gap-1.5">
                <button
                  type="button"
                  disabled={reviewMutation.isPending}
                  onClick={() => reviewMutation.mutate("daily")}
                  className="rounded border border-rule bg-paper px-2.5 py-1 text-[11px] font-medium text-ink hover:bg-stone disabled:opacity-50"
                >
                  Daily review
                </button>
                <button
                  type="button"
                  disabled={reviewMutation.isPending}
                  onClick={() => reviewMutation.mutate("weekly")}
                  className="rounded bg-forest px-2.5 py-1 text-[11px] font-medium text-white hover:bg-forest-soft disabled:opacity-50"
                >
                  Weekly review
                </button>
              </div>
            </div>

            {reviews.length === 0 ? (
              <p className="text-xs text-graphite">
                No reviews generated yet. Generate a daily or weekly review above.
              </p>
            ) : (
              <ul className="space-y-3">
                {reviews.map((rev) => (
                  <li key={rev.id} className="rounded border border-rule bg-paper p-3 space-y-1.5 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-medium uppercase tracking-[0.06em] text-forest">
                        {rev.review_type} ({rev.period_start} → {rev.period_end})
                      </span>
                      <span className="text-[11px] text-ash">{rev.generated_by}</span>
                    </div>
                    <p className="text-ink leading-relaxed">{rev.summary}</p>
                    {rev.next_focus ? (
                      <div className="text-graphite">
                        <strong className="text-ink">Next focus:</strong> {rev.next_focus}
                      </div>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      ) : null}

      <section className="divide-y divide-rule rounded-lg border border-rule bg-surface">
        {activities.length === 0 ? (
          <div className="p-6 text-center text-xs text-graphite">No activity logged yet.</div>
        ) : (
          activities.map((entry) => (
            <div key={entry.id} className="p-4 sm:px-5 flex items-start justify-between gap-4">
              <div className="flex items-start gap-3">
                <History className="mt-0.5 h-4 w-4 text-ash shrink-0" />
                <div>
                  <div className="text-sm font-medium text-ink">
                    {entry.action}{" "}
                    <span className="font-normal text-graphite">• {entry.entityType}</span>
                  </div>
                  <p className="mt-0.5 text-xs text-graphite">{entry.detail}</p>
                </div>
              </div>
              <div className="text-right shrink-0">
                <span className="rounded bg-stone px-1.5 py-0.5 text-[10.5px] font-medium uppercase tracking-[0.06em] text-graphite">
                  {entry.actor}
                </span>
                <div className="mt-1 text-[11px] text-ash">{entry.timestamp}</div>
              </div>
            </div>
          ))
        )}
      </section>
    </div>
  );
}

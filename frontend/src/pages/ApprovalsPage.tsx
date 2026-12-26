import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, Pencil, Send, ShieldCheck, X } from "lucide-react";
import { PageHeader } from "../components/ui/PageHeader";
import { PreviewTag } from "../components/ui/PreviewTag";
import { useWorkspace } from "../context/WorkspaceContext";
import { editApprovalApi, executeApprovalApi } from "../lib/api";

export function ApprovalsPage() {
  const { approvals, decideApproval, isLiveBackend, connectionLabel } = useWorkspace();
  const queryClient = useQueryClient();
  const [filter, setFilter] = useState<"pending" | "decided" | "all">("pending");
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editBody, setEditBody] = useState("");
  const [execError, setExecError] = useState<string | null>(null);

  const editMutation = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: Record<string, unknown> }) =>
      editApprovalApi(id, { payload }),
    onSuccess: () => {
      setEditingId(null);
      setExecError(null);
      void queryClient.invalidateQueries({ queryKey: ["approvals"] });
      void queryClient.invalidateQueries({ queryKey: ["activity"] });
    },
    onError: (err) => {
      setExecError(err instanceof Error ? err.message : "Failed to edit approval.");
    },
  });

  const executeMutation = useMutation({
    mutationFn: executeApprovalApi,
    onSuccess: () => {
      setExecError(null);
      void queryClient.invalidateQueries({ queryKey: ["approvals"] });
      void queryClient.invalidateQueries({ queryKey: ["activity"] });
    },
    onError: (err) => {
      setExecError(err instanceof Error ? err.message : "Failed to execute approved action.");
    },
  });

  const filtered = approvals.filter((a) => {
    if (filter === "pending") return a.status === "pending";
    if (filter === "decided") return a.status !== "pending";
    return true;
  });

  return (
    <div className="space-y-6">
      <PageHeader
        meta="Autonomy Gate"
        title="Approvals"
        subtitle="Every external action requires your explicit, auditable permission for the exact payload."
        actions={<PreviewTag live={isLiveBackend} label={`Preview data (${connectionLabel})`} />}
      />

      {execError ? (
        <div role="alert" className="rounded-md border border-crimson/25 bg-crimson-tint px-4 py-2.5 text-xs text-crimson">
          {execError}
        </div>
      ) : null}

      <div className="flex flex-wrap gap-1.5 border-b border-rule pb-3">
        {(["pending", "decided", "all"] as const).map((tab) => (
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

      {filtered.length === 0 ? (
        <div className="rounded-lg border border-rule bg-surface p-8 text-center text-sm text-graphite">
          No {filter === "pending" ? "pending" : ""} approval requests right now.
        </div>
      ) : (
        <div className="space-y-4">
          {filtered.map((item) => (
            <article
              key={item.id}
              className="rounded-lg border border-rule bg-surface p-5 space-y-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <ShieldCheck className="h-4 w-4 text-forest" />
                  <span className="text-[11px] font-medium uppercase tracking-[0.08em] text-ochre">
                    {item.actionType.replace("_", " ")}
                  </span>
                </div>
                <div className="flex items-center gap-2 text-xs">
                  <span className="text-ash">{item.requestedAt}</span>
                  <span
                    className={[
                      "rounded px-2 py-0.5 text-[11px] font-medium capitalize",
                      item.status === "approved"
                        ? "bg-forest-tint text-forest"
                        : item.status === "rejected"
                          ? "bg-crimson-tint text-crimson"
                          : "bg-ochre-tint text-ochre",
                    ].join(" ")}
                  >
                    {item.status}
                  </span>
                </div>
              </div>

              <h2 className="font-editorial text-xl font-normal text-ink">{item.title}</h2>
              <p className="text-sm text-graphite">{item.description}</p>
              {editingId === item.id ? (
                <div className="space-y-2">
                  <textarea
                    rows={4}
                    value={editBody}
                    onChange={(e) => setEditBody(e.target.value)}
                    className="w-full rounded-md border border-rule bg-paper px-3 py-2 font-mono text-xs text-ink focus:border-forest focus:bg-surface focus:outline-none"
                  />
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={editMutation.isPending}
                      onClick={() => {
                        try {
                          const parsed = JSON.parse(editBody) as Record<string, unknown>;
                          editMutation.mutate({ id: item.id, payload: parsed });
                        } catch {
                          setExecError("Edited payload must be valid JSON.");
                        }
                      }}
                      className="rounded bg-forest px-3 py-1 text-xs font-medium text-white hover:bg-forest-soft"
                    >
                      Save payload
                    </button>
                    <button
                      type="button"
                      onClick={() => setEditingId(null)}
                      className="rounded border border-rule bg-surface px-3 py-1 text-xs text-graphite"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              ) : (
                <div className="rounded border border-rule bg-paper px-3 py-2 font-mono text-xs text-graphite break-all">
                  {item.targetSummary}
                </div>
              )}

              {item.status === "pending" ? (
                <div className="pt-2 flex flex-col gap-3 sm:flex-row sm:items-center">
                  <input
                    type="text"
                    value={notes[item.id] ?? ""}
                    onChange={(e) =>
                      setNotes((prev) => ({ ...prev, [item.id]: e.target.value }))
                    }
                    placeholder="Optional decision note for audit log..."
                    className="flex-1 rounded-md border border-rule bg-paper px-3 py-1.5 text-xs text-ink placeholder:text-ash focus:border-forest focus:bg-surface focus:outline-none"
                  />
                  <div className="flex items-center gap-2 shrink-0">
                    {isLiveBackend ? (
                      <button
                        type="button"
                        onClick={() => {
                          setEditingId(item.id);
                          setEditBody(item.targetSummary);
                        }}
                        className="inline-flex items-center gap-1 rounded-md border border-rule bg-surface px-2.5 py-1.5 text-xs font-medium text-graphite hover:text-ink"
                      >
                        <Pencil className="h-3 w-3" /> Edit
                      </button>
                    ) : null}
                    <button
                      type="button"
                      onClick={() => decideApproval(item.id, "approved", notes[item.id])}
                      className="inline-flex items-center gap-1 rounded-md bg-forest px-3.5 py-1.5 text-xs font-medium text-white hover:bg-forest-soft transition-colors"
                    >
                      <Check className="h-3.5 w-3.5" /> Approve exact action
                    </button>
                    <button
                      type="button"
                      onClick={() => decideApproval(item.id, "rejected", notes[item.id])}
                      className="inline-flex items-center gap-1 rounded-md border border-rule bg-surface px-3.5 py-1.5 text-xs font-medium text-crimson hover:bg-crimson-tint transition-colors"
                    >
                      <X className="h-3.5 w-3.5" /> Reject
                    </button>
                  </div>
                </div>
              ) : (
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-graphite">
                  <span>
                    Decided {item.decidedAt}
                    {item.decisionNote ? ` • Note: ${item.decisionNote}` : ""}
                  </span>
                  {item.status === "approved" &&
                  ["send_email", "send_whatsapp", "calendar_event", "create_drive_doc"].includes(item.actionType) &&
                  isLiveBackend ? (
                    <button
                      type="button"
                      disabled={executeMutation.isPending}
                      onClick={() => executeMutation.mutate(item.id)}
                      className="inline-flex items-center gap-1.5 rounded-md bg-forest px-3 py-1.5 text-xs font-medium text-white hover:bg-forest-soft disabled:opacity-50"
                    >
                      <Send className="h-3.5 w-3.5" />
                      <span>{executeMutation.isPending ? "Executing..." : "Execute approved action"}</span>
                    </button>
                  ) : null}
                </div>
              )}
            </article>
          ))}
        </div>
      )}
    </div>
  );
}

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  ArrowUpRight,
  Mail,
  MessageSquare,
  RefreshCw,
  Search,
  Send,
} from "lucide-react";
import { PageHeader } from "../components/ui/PageHeader";
import { PreviewTag } from "../components/ui/PreviewTag";
import { useWorkspace } from "../context/WorkspaceContext";
import {
  draftReplyApi,
  fetchGoogleStatus,
  fetchMessagesApi,
  fetchThreadMessagesApi,
  syncGmailApi,
  type ApiMessage,
} from "../lib/api";

export function CommunicationsPage() {
  const { isLiveBackend, connectionLabel } = useWorkspace();
  const queryClient = useQueryClient();
  const [box, setBox] = useState<"all" | "inbox" | "unread" | "important" | "sent">("inbox");
  const [category, setCategory] = useState<"all" | "urgent" | "needs_reply" | "fyi">("all");
  const [selectedAccountId, setSelectedAccountId] = useState<string>("");
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedMsg, setSelectedMsg] = useState<ApiMessage | null>(null);
  const [replyGuidance, setReplyGuidance] = useState("");
  const [draftNotice, setDraftNotice] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const googleQuery = useQuery({
    queryKey: ["google-status"],
    queryFn: fetchGoogleStatus,
    enabled: isLiveBackend,
    retry: false,
  });

  const messagesQuery = useQuery({
    queryKey: ["gmail-messages", box, category, selectedAccountId, searchQuery],
    queryFn: () =>
      fetchMessagesApi({
        box,
        category,
        integration_id: selectedAccountId || undefined,
        q: searchQuery,
      }),
    enabled: isLiveBackend,
    retry: false,
  });

  const threadQuery = useQuery({
    queryKey: ["gmail-thread", selectedMsg?.thread_id],
    queryFn: () => fetchThreadMessagesApi(selectedMsg!.thread_id!),
    enabled: Boolean(isLiveBackend && selectedMsg?.thread_id),
    retry: false,
  });

  const syncMutation = useMutation({
    mutationFn: (fullSync: boolean) => syncGmailApi(fullSync),
    onSuccess: () => {
      setActionError(null);
      void queryClient.invalidateQueries({ queryKey: ["gmail-messages"] });
      void queryClient.invalidateQueries({ queryKey: ["google-status"] });
      void queryClient.invalidateQueries({ queryKey: ["activity"] });
    },
    onError: (err) => {
      setActionError(err instanceof Error ? err.message : "Failed to sync Gmail.");
      void queryClient.invalidateQueries({ queryKey: ["google-status"] });
    },
  });

  const draftMutation = useMutation({
    mutationFn: ({ messageId, instructions }: { messageId: string; instructions?: string }) =>
      draftReplyApi(messageId, instructions),
    onSuccess: (data) => {
      setActionError(null);
      setReplyGuidance("");
      setDraftNotice(`Queued approval for reply to ${data.to_email}.`);
      void queryClient.invalidateQueries({ queryKey: ["approvals"] });
      void queryClient.invalidateQueries({ queryKey: ["activity"] });
    },
    onError: (err) => {
      setActionError(err instanceof Error ? err.message : "Failed to draft reply.");
    },
  });

  const connected = Boolean(googleQuery.data?.connected);

  // Automatic background incremental sync every 5 minutes while connected
  useEffect(() => {
    if (!isLiveBackend || !connected) return;
    const timer = window.setInterval(() => {
      if (!syncMutation.isPending) {
        syncMutation.mutate(false);
      }
    }, 5 * 60 * 1000);
    return () => window.clearInterval(timer);
  }, [isLiveBackend, connected, syncMutation]);

  const messages = messagesQuery.data ?? [];
  const threadMessages = threadQuery.data ?? (selectedMsg ? [selectedMsg] : []);

  return (
    <div className="space-y-6">
      <PageHeader
        meta="Inbox & Follow-ups"
        title="Communications"
        subtitle="Synchronized Gmail inbox, conversations, AI summaries, and approval-gated reply drafts."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <PreviewTag
              live={connected}
              label={isLiveBackend ? "Google disconnected" : connectionLabel}
            />
            {connected ? (
              <>
                <button
                  type="button"
                  disabled={syncMutation.isPending}
                  onClick={() => syncMutation.mutate(false)}
                  className="inline-flex items-center gap-1.5 rounded-md bg-forest px-3 py-1.5 text-xs font-medium text-white hover:bg-forest-soft disabled:opacity-60 transition-colors"
                >
                  <RefreshCw
                    className={`h-3.5 w-3.5 ${syncMutation.isPending ? "animate-spin" : ""}`}
                  />
                  <span>{syncMutation.isPending ? "Syncing..." : "Sync Gmail"}</span>
                </button>
                <button
                  type="button"
                  disabled={syncMutation.isPending}
                  onClick={() => syncMutation.mutate(true)}
                  className="rounded-md border border-rule bg-surface px-2.5 py-1.5 text-xs font-medium text-graphite hover:text-ink disabled:opacity-50"
                  title="Re-run initial paginated sync"
                >
                  Full sync
                </button>
              </>
            ) : null}
          </div>
        }
      />

      {connected ? (
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-graphite border-b border-rule pb-3">
          <span>
            Account: <strong className="text-ink">{googleQuery.data?.account_email}</strong>
          </span>
          <span className="tabular-nums text-ash">
            {googleQuery.data?.last_synced_at
              ? `Last synced ${new Date(googleQuery.data.last_synced_at).toLocaleString()}`
              : "Not synced yet"}
            {googleQuery.data?.gmail_history_id
              ? ` • History #${googleQuery.data.gmail_history_id}`
              : ""}
          </span>
        </div>
      ) : null}

      {googleQuery.data?.sync_error || actionError ? (
        <div
          role="alert"
          className="rounded-md border border-crimson/25 bg-crimson-tint px-4 py-2.5 text-xs text-crimson flex items-start gap-2"
        >
          <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
          <span>{actionError || googleQuery.data?.sync_error}</span>
        </div>
      ) : null}

      {draftNotice ? (
        <div
          role="status"
          className="rounded-md border border-forest/25 bg-forest-tint px-4 py-2.5 text-xs text-forest flex items-center justify-between"
        >
          <span>{draftNotice}</span>
          <Link to="/approvals" className="font-medium underline inline-flex items-center gap-1">
            Review in Approvals <ArrowUpRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      ) : null}

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between border-b border-rule pb-3">
        <div className="flex flex-wrap gap-1.5">
          {(["inbox", "unread", "important", "sent", "all"] as const).map((tab) => (
            <button
              key={tab}
              type="button"
              onClick={() => setBox(tab)}
              className={[
                "rounded px-2.5 py-1 text-xs font-medium capitalize transition-colors",
                box === tab
                  ? "bg-ink text-white"
                  : "text-graphite hover:bg-stone hover:text-ink",
              ].join(" ")}
            >
              {tab}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {googleQuery.data?.accounts && googleQuery.data.accounts.length > 1 ? (
            <select
              value={selectedAccountId}
              onChange={(e) => setSelectedAccountId(e.target.value)}
              aria-label="Filter by Google account"
              className="rounded-md border border-rule bg-surface px-2.5 py-1.5 text-xs text-ink focus:border-forest focus:outline-none"
            >
              <option value="">All accounts</option>
              {googleQuery.data.accounts
                .filter((a) => a.connected)
                .map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.account_email}
                  </option>
                ))}
            </select>
          ) : null}

          <select
            value={category}
            onChange={(e) =>
              setCategory(e.target.value as "all" | "urgent" | "needs_reply" | "fyi")
            }
            aria-label="Filter by category"
            className="rounded-md border border-rule bg-surface px-2.5 py-1.5 text-xs text-ink focus:border-forest focus:outline-none"
          >
            <option value="all">All categories</option>
            <option value="urgent">Urgent</option>
            <option value="needs_reply">Needs reply</option>
            <option value="fyi">FYI</option>
          </select>

          <div className="relative w-full sm:w-56">
            <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-ash" />
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search sender or subject..."
              aria-label="Search messages"
              className="w-full rounded-md border border-rule bg-surface pl-8 pr-3 py-1.5 text-xs text-ink placeholder:text-ash focus:border-forest focus:outline-none"
            />
          </div>
        </div>
      </div>

      {!isLiveBackend ? (
        <div className="rounded-lg border border-rule bg-surface p-8 text-center text-sm text-graphite">
          Start the FastAPI backend to connect Gmail and view synced messages.
        </div>
      ) : !connected && messages.length === 0 ? (
        <div className="rounded-lg border border-rule bg-surface p-8 text-center space-y-2">
          <p className="text-sm text-graphite">
            Connect your Google account in Settings to sync and categorise your Gmail inbox.
          </p>
          <Link
            to="/settings"
            className="inline-flex items-center gap-1 text-xs font-medium text-forest hover:underline"
          >
            Go to Settings <ArrowUpRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      ) : messagesQuery.isLoading ? (
        <div className="rounded-lg border border-rule bg-surface p-8 text-center text-sm text-graphite">
          Loading messages...
        </div>
      ) : messages.length === 0 ? (
        <div className="rounded-lg border border-rule bg-surface p-8 text-center text-sm text-graphite">
          No messages match this view. Click &ldquo;Sync Gmail&rdquo; to fetch recent messages.
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="lg:col-span-6 divide-y divide-rule rounded-lg border border-rule bg-surface">
            {messages.map((item) => {
              const isSelected = selectedMsg?.id === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setSelectedMsg(item)}
                  className={[
                    "w-full text-left p-4 space-y-1.5 transition-colors hover:bg-paper/70",
                    isSelected ? "bg-forest-tint/40" : "",
                  ].join(" ")}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 min-w-0">
                      <Mail
                        className={`h-3.5 w-3.5 shrink-0 ${
                          item.is_unread ? "text-forest" : "text-ash"
                        }`}
                      />
                      <span
                        className={`text-xs truncate ${
                          item.is_unread ? "font-semibold text-ink" : "font-medium text-ink"
                        }`}
                      >
                        {item.sender_name || item.sender_email || "Unknown"}
                      </span>
                      <span
                        className={[
                          "rounded px-1.5 py-0.5 text-[10px] font-medium capitalize shrink-0",
                          item.category === "urgent"
                            ? "bg-crimson-tint text-crimson"
                            : item.category === "needs_reply"
                              ? "bg-ochre-tint text-ochre"
                              : "bg-stone text-graphite",
                        ].join(" ")}
                      >
                        {item.category.replace("_", " ")}
                      </span>
                    </div>
                    <span className="text-[11px] text-ash tabular-nums shrink-0">
                      {item.received_at
                        ? new Date(item.received_at).toLocaleDateString()
                        : ""}
                    </span>
                  </div>
                  <div className="text-xs font-medium text-ink truncate">{item.subject}</div>
                  <p className="text-[11.5px] text-graphite line-clamp-2">
                    {item.ai_summary || item.snippet}
                  </p>
                </button>
              );
            })}
          </div>

          <div className="lg:col-span-6 rounded-lg border border-rule bg-surface p-5 space-y-4 h-fit">
            {!selectedMsg ? (
              <div className="py-12 text-center text-xs text-graphite space-y-2">
                <MessageSquare className="h-5 w-5 text-ash mx-auto" />
                <p>Select a message to read the conversation thread and draft a reply.</p>
              </div>
            ) : (
              <>
                <div className="border-b border-rule pb-3 space-y-1">
                  <h2 className="font-editorial text-xl font-normal text-ink">
                    {selectedMsg.subject}
                  </h2>
                  <div className="text-xs text-graphite">
                    From: <strong className="text-ink">{selectedMsg.sender_name}</strong>{" "}
                    {selectedMsg.sender_email ? `<${selectedMsg.sender_email}>` : ""}
                  </div>
                </div>

                <div className="space-y-3 max-h-96 overflow-y-auto pr-1">
                  {threadMessages.map((tm) => (
                    <div key={tm.id} className="rounded border border-rule bg-paper p-3.5 space-y-1.5">
                      <div className="flex items-center justify-between text-[11px] text-ash">
                        <span className="font-medium text-ink">
                          {tm.sender_name || tm.sender_email}
                        </span>
                        <span className="tabular-nums">
                          {tm.received_at ? new Date(tm.received_at).toLocaleString() : ""}
                        </span>
                      </div>
                      <p className="text-xs text-ink whitespace-pre-wrap leading-relaxed">
                        {tm.body_text || tm.snippet}
                      </p>
                    </div>
                  ))}
                </div>

                {selectedMsg.sender_email ? (
                  <div className="border-t border-rule pt-3 space-y-2">
                    <input
                      type="text"
                      value={replyGuidance}
                      onChange={(e) => setReplyGuidance(e.target.value)}
                      placeholder="Optional reply instructions for Smiley..."
                      className="w-full rounded-md border border-rule bg-paper px-3 py-1.5 text-xs text-ink focus:border-forest focus:bg-surface focus:outline-none"
                    />
                    <button
                      type="button"
                      disabled={draftMutation.isPending}
                      onClick={() =>
                        draftMutation.mutate({
                          messageId: selectedMsg.id,
                          instructions: replyGuidance.trim() || undefined,
                        })
                      }
                      className="inline-flex items-center gap-1.5 rounded-md bg-forest px-3 py-1.5 text-xs font-medium text-white hover:bg-forest-soft disabled:opacity-50"
                    >
                      <Send className="h-3.5 w-3.5" />
                      <span>
                        {draftMutation.isPending ? "Drafting..." : "Draft reply for approval"}
                      </span>
                    </button>
                  </div>
                ) : null}
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

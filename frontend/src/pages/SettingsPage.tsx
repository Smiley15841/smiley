import { useEffect, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Brain, Cpu, GitBranch, Link2, Lock, MessageCircle, Monitor, Plus, Server, ShieldCheck, Square, Trash2, Unlink } from "lucide-react";
import { PageHeader } from "../components/ui/PageHeader";
import {
  cancelAllDesktopCommandsApi,
  createAiMemoryApi,
  deleteAiMemoryApi,
  disconnectGoogleAccountApi,
  exchangeGoogleCodeApi,
  fetchAIStatus,
  fetchAiMemories,
  fetchAiUsage,
  fetchBackendHealth,
  fetchDesktopStatusApi,
  fetchGitHubRepoApi,
  fetchGoogleAuthUrl,
  fetchGoogleStatus,
  fetchWhatsAppStatusApi,
  pairDesktopAgentApi,
  type ApiAiMemory,
} from "../lib/api";

export function SettingsPage() {
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const [googleNotice, setGoogleNotice] = useState<string | null>(null);
  const [googleError, setGoogleError] = useState<string | null>(null);

  const healthQuery = useQuery({
    queryKey: ["backend-health"],
    queryFn: fetchBackendHealth,
    retry: false,
  });

  const googleQuery = useQuery({
    queryKey: ["google-status"],
    queryFn: fetchGoogleStatus,
    enabled: healthQuery.isSuccess,
    retry: false,
  });

  useEffect(() => {
    const code = searchParams.get("google_code");
    const state = searchParams.get("google_state");
    const err = searchParams.get("google_error");

    if (err) {
      setGoogleError(`Google OAuth error: ${err}`);
      setSearchParams({}, { replace: true });
      return;
    }
    if (code && state && healthQuery.isSuccess) {
      setSearchParams({}, { replace: true });
      exchangeGoogleCodeApi(code, state)
        .then((res) => {
          setGoogleNotice(`Connected Google account: ${res.account_email ?? "Connected"}`);
          void queryClient.invalidateQueries({ queryKey: ["google-status"] });
        })
        .catch((e: unknown) => {
          setGoogleError(e instanceof Error ? e.message : "Failed to complete Google OAuth.");
        });
    }
  }, [searchParams, setSearchParams, healthQuery.isSuccess, queryClient]);

  const [selectedServices, setSelectedServices] = useState<string[]>(["gmail", "calendar"]);

  const handleConnectGoogle = async () => {
    setGoogleError(null);
    setGoogleNotice(null);
    try {
      const { url } = await fetchGoogleAuthUrl(selectedServices);
      window.location.href = url;
    } catch (e) {
      setGoogleError(e instanceof Error ? e.message : "Failed to start Google OAuth.");
    }
  };

  const disconnectAccountMutation = useMutation({
    mutationFn: disconnectGoogleAccountApi,
    onSuccess: () => {
      setGoogleNotice("Google account disconnected.");
      void queryClient.invalidateQueries({ queryKey: ["google-status"] });
    },
  });

  const aiQuery = useQuery({
    queryKey: ["ai-status"],
    queryFn: fetchAIStatus,
    retry: false,
  });

  const memoriesQuery = useQuery({
    queryKey: ["ai-memories"],
    queryFn: fetchAiMemories,
    enabled: healthQuery.isSuccess,
    retry: false,
  });

  const usageQuery = useQuery({
    queryKey: ["ai-usage"],
    queryFn: fetchAiUsage,
    enabled: healthQuery.isSuccess,
    retry: false,
  });

  const desktopQuery = useQuery({
    queryKey: ["desktop-status"],
    queryFn: fetchDesktopStatusApi,
    enabled: healthQuery.isSuccess,
    retry: false,
  });

  const [deviceName, setDeviceName] = useState("Windows-PC");
  const [pairedCreds, setPairedCreds] = useState<{
    agent_id: string;
    agent_token: string;
  } | null>(null);

  const pairMutation = useMutation({
    mutationFn: pairDesktopAgentApi,
    onSuccess: (data) => {
      setPairedCreds({ agent_id: data.agent_id, agent_token: data.agent_token });
      void queryClient.invalidateQueries({ queryKey: ["desktop-status"] });
    },
  });

  const stopDesktopMutation = useMutation({
    mutationFn: cancelAllDesktopCommandsApi,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["desktop-status"] });
    },
  });

  const whatsappQuery = useQuery({
    queryKey: ["whatsapp-status"],
    queryFn: fetchWhatsAppStatusApi,
    enabled: healthQuery.isSuccess,
    retry: false,
  });

  const [repoInput, setRepoInput] = useState("fastapi/fastapi");
  const [activeRepo, setActiveRepo] = useState<{ owner: string; repo: string } | null>(null);
  const githubQuery = useQuery({
    queryKey: ["github-repo", activeRepo?.owner, activeRepo?.repo],
    queryFn: () => fetchGitHubRepoApi(activeRepo!.owner, activeRepo!.repo),
    enabled: Boolean(healthQuery.isSuccess && activeRepo),
    retry: false,
  });

  const [memTitle, setMemTitle] = useState("");
  const [memType, setMemType] = useState<ApiAiMemory["source_type"]>("preference");
  const [memContent, setMemContent] = useState("");
  const [memError, setMemError] = useState<string | null>(null);

  const createMemMutation = useMutation({
    mutationFn: createAiMemoryApi,
    onSuccess: () => {
      setMemTitle("");
      setMemContent("");
      setMemError(null);
      void queryClient.invalidateQueries({ queryKey: ["ai-memories"] });
    },
    onError: (err) => {
      setMemError(err instanceof Error ? err.message : "Failed to save memory.");
    },
  });

  const deleteMemMutation = useMutation({
    mutationFn: deleteAiMemoryApi,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["ai-memories"] });
    },
  });

  const handleAddMemory = (e: FormEvent) => {
    e.preventDefault();
    setMemError(null);
    if (!memTitle.trim() || !memContent.trim()) {
      setMemError("Both memory title and content are required.");
      return;
    }
    createMemMutation.mutate({
      source_type: memType,
      title: memTitle.trim(),
      content: memContent.trim(),
    });
  };

  return (
    <div className="space-y-6">
      <PageHeader
        meta="Configuration"
        title="Settings"
        subtitle="Backend connection, free-first AI provider status, persistent memory, and token usage."
      />

      {/* Computer Control (Local Windows Desktop Agent) */}
      {healthQuery.isSuccess ? (
        <section className="rounded-lg border border-rule bg-surface p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-rule pb-3">
            <div className="flex items-center gap-2">
              <Monitor className="h-4 w-4 text-forest" />
              <h2 className="font-editorial text-lg font-normal text-ink">
                Computer Control (Windows Desktop Agent)
              </h2>
            </div>
            <div className="flex items-center gap-2">
              {desktopQuery.data?.agents.some((a) => a.online) ? (
                <span className="rounded bg-forest-tint px-2 py-0.5 text-[11px] font-medium text-forest">
                  Agent online
                </span>
              ) : (
                <span className="rounded bg-stone px-2 py-0.5 text-[11px] font-medium text-graphite">
                  Agent offline
                </span>
              )}
              <button
                type="button"
                disabled={stopDesktopMutation.isPending}
                onClick={() => stopDesktopMutation.mutate()}
                className="inline-flex items-center gap-1 rounded border border-crimson/30 bg-crimson-tint px-2.5 py-1 text-[11px] font-medium text-crimson"
              >
                <Square className="h-3 w-3" /> Stop all
              </button>
            </div>
          </div>

          <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
            <input
              value={deviceName}
              onChange={(e) => setDeviceName(e.target.value)}
              placeholder="Device name (e.g., Windows-Laptop)"
              className="rounded-md border border-rule bg-paper px-3 py-1.5 text-xs text-ink focus:border-forest focus:bg-surface focus:outline-none"
            />
            <button
              type="button"
              disabled={!deviceName.trim() || pairMutation.isPending}
              onClick={() => pairMutation.mutate(deviceName.trim())}
              className="rounded-md bg-forest px-3 py-1.5 text-xs font-medium text-white hover:bg-forest-soft disabled:opacity-50"
            >
              {pairMutation.isPending ? "Pairing..." : "Pair Desktop Agent"}
            </button>
          </div>

          {pairedCreds ? (
            <div className="rounded border border-forest/25 bg-forest-tint/50 p-3 text-xs space-y-1">
              <div className="font-medium text-forest">
                Copy these one-time credentials into desktop_agent/.env:
              </div>
              <pre className="font-mono text-[11px] text-ink overflow-x-auto">
                {`SMILEY_AGENT_ID=${pairedCreds.agent_id}\nSMILEY_AGENT_TOKEN=${pairedCreds.agent_token}`}
              </pre>
            </div>
          ) : null}

          {desktopQuery.data?.agents.length ? (
            <div className="space-y-2 text-xs">
              {desktopQuery.data.agents.map((ag) => (
                <div key={ag.id} className="rounded border border-rule bg-paper p-3 flex flex-wrap justify-between gap-2">
                  <div>
                    <strong className="text-ink">{ag.device_name}</strong>{" "}
                    <span className="text-ash">({ag.status})</span>
                    {ag.capabilities.apps?.length ? (
                      <div className="text-[11px] text-graphite mt-0.5">
                        Apps: {ag.capabilities.apps.join(", ")} • Browser: {ag.capabilities.browser || "playwright"}
                      </div>
                    ) : null}
                  </div>
                  {ag.current_operation ? (
                    <span className="text-forest font-medium">{ag.current_operation}</span>
                  ) : null}
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-graphite">
              No desktop agent paired yet. See <code className="font-mono">desktop_agent/README.md</code>.
            </p>
          )}
        </section>
      ) : null}

      {/* M5 Expanded Integrations: GitHub & WhatsApp Business */}
      {healthQuery.isSuccess ? (
        <div className="grid gap-4 md:grid-cols-2">
          <section className="rounded-lg border border-rule bg-surface p-5 space-y-3">
            <div className="flex items-center gap-2 text-sm font-medium text-ink">
              <GitBranch className="h-4 w-4 text-forest" />
              <span>GitHub Project Monitor</span>
            </div>
            <div className="flex gap-2">
              <input
                value={repoInput}
                onChange={(e) => setRepoInput(e.target.value)}
                placeholder="owner/repo"
                className="flex-1 rounded-md border border-rule bg-paper px-3 py-1.5 text-xs text-ink focus:border-forest focus:bg-surface focus:outline-none"
              />
              <button
                type="button"
                onClick={() => {
                  const [owner, repo] = repoInput.split("/").map((s) => s.trim());
                  if (owner && repo) setActiveRepo({ owner, repo });
                }}
                className="rounded-md bg-forest px-3 py-1.5 text-xs font-medium text-white hover:bg-forest-soft"
              >
                Inspect
              </button>
            </div>
            {githubQuery.isLoading ? (
              <p className="text-xs text-graphite">Fetching repository...</p>
            ) : githubQuery.isError ? (
              <p className="text-xs text-crimson">
                {githubQuery.error instanceof Error ? githubQuery.error.message : "Failed to fetch repo."}
              </p>
            ) : githubQuery.data ? (
              <div className="text-xs space-y-1.5">
                <div className="font-medium text-ink">
                  {githubQuery.data.full_name} •{" "}
                  <span className="tabular-nums text-graphite">
                    {githubQuery.data.open_issues_count} open issues
                  </span>
                </div>
                <ul className="space-y-1 text-[11px] text-graphite">
                  {githubQuery.data.recent_issues.slice(0, 4).map((iss) => (
                    <li key={iss.number} className="truncate">
                      #{iss.number} {iss.title}
                    </li>
                  ))}
                </ul>
              </div>
            ) : (
              <p className="text-xs text-graphite">Enter owner/repo to monitor open issues and PRs.</p>
            )}
          </section>

          <section className="rounded-lg border border-rule bg-surface p-5 space-y-2">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm font-medium text-ink">
                <MessageCircle className="h-4 w-4 text-forest" />
                <span>WhatsApp Business Platform</span>
              </div>
              <span
                className={[
                  "rounded px-2 py-0.5 text-[11px] font-medium",
                  whatsappQuery.data?.configured
                    ? "bg-forest-tint text-forest"
                    : "bg-stone text-graphite",
                ].join(" ")}
              >
                {whatsappQuery.data?.configured ? "Configured" : "Not configured"}
              </span>
            </div>
            <p className="text-xs text-graphite leading-relaxed">
              {whatsappQuery.data?.message ??
                "Official Meta Cloud API integration; all outbound messages require approval."}
            </p>
          </section>
        </div>
      ) : null}

      <div className="grid gap-4 md:grid-cols-2">
        <section className="rounded-lg border border-rule bg-surface p-5">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-medium text-ink">
              <Server className="h-4 w-4 text-forest" />
              <span>Backend API</span>
            </div>
            <span
              className={[
                "rounded px-2 py-0.5 text-[11px] font-medium",
                healthQuery.isSuccess
                  ? "bg-forest-tint text-forest"
                  : healthQuery.isError
                    ? "bg-crimson-tint text-crimson"
                    : "bg-stone text-graphite",
              ].join(" ")}
            >
              {healthQuery.isLoading
                ? "Checking..."
                : healthQuery.isSuccess
                  ? "Connected"
                  : "Offline"}
            </span>
          </div>
          <p className="mt-2 text-xs text-graphite">
            {healthQuery.isSuccess
              ? `Service: ${healthQuery.data.service} (${healthQuery.data.environment})`
              : "Start the FastAPI backend on port 8000 to verify live API connectivity."}
          </p>
        </section>

        <section className="rounded-lg border border-rule bg-surface p-5">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-medium text-ink">
              <Cpu className="h-4 w-4 text-forest" />
              <span>AI Provider (Free-First)</span>
            </div>
            <span
              className={[
                "rounded px-2 py-0.5 text-[11px] font-medium",
                aiQuery.data?.configured
                  ? "bg-forest-tint text-forest"
                  : "bg-ochre-tint text-ochre",
              ].join(" ")}
            >
              {aiQuery.isLoading
                ? "Checking..."
                : aiQuery.data?.configured
                  ? `${aiQuery.data.provider} (${aiQuery.data.model})`
                  : "Not configured"}
            </span>
          </div>
          <p className="mt-2 text-xs text-graphite">
            {aiQuery.data?.message ??
              "Provider status is read from server-side environment variables when the backend is running."}
          </p>
        </section>
      </div>

      {/* Persistent AI Memory (RAG) & Token Usage */}
      {healthQuery.isSuccess ? (
        <div className="grid gap-6 lg:grid-cols-12">
          <section className="lg:col-span-7 rounded-lg border border-rule bg-surface p-5 space-y-4">
            <div className="flex items-center justify-between border-b border-rule pb-3">
              <div className="flex items-center gap-2">
                <Brain className="h-4 w-4 text-forest" />
                <h2 className="font-editorial text-lg font-normal text-ink">
                  Persistent AI Memory
                </h2>
              </div>
              <span className="text-xs text-ash tabular-nums">
                {memoriesQuery.data?.length ?? 0} stored
              </span>
            </div>

            <form onSubmit={handleAddMemory} className="space-y-3" noValidate>
              <div className="grid gap-3 sm:grid-cols-3">
                <input
                  value={memTitle}
                  onChange={(e) => setMemTitle(e.target.value)}
                  placeholder="Memory title (e.g., Sleep window)"
                  className="sm:col-span-2 rounded-md border border-rule bg-paper px-3 py-1.5 text-xs text-ink focus:border-forest focus:bg-surface focus:outline-none"
                />
                <select
                  value={memType}
                  onChange={(e) => setMemType(e.target.value as ApiAiMemory["source_type"])}
                  className="rounded-md border border-rule bg-paper px-3 py-1.5 text-xs text-ink focus:border-forest focus:bg-surface focus:outline-none"
                >
                  <option value="preference">Preference</option>
                  <option value="decision">Decision</option>
                  <option value="note">Note</option>
                </select>
              </div>
              <div className="flex gap-2">
                <input
                  value={memContent}
                  onChange={(e) => setMemContent(e.target.value)}
                  placeholder="Context Smiley should remember for RAG..."
                  className="flex-1 rounded-md border border-rule bg-paper px-3 py-1.5 text-xs text-ink focus:border-forest focus:bg-surface focus:outline-none"
                />
                <button
                  type="submit"
                  disabled={createMemMutation.isPending}
                  className="inline-flex items-center gap-1 rounded-md bg-forest px-3 py-1.5 text-xs font-medium text-white hover:bg-forest-soft disabled:opacity-50"
                >
                  <Plus className="h-3.5 w-3.5" /> Save
                </button>
              </div>
              {memError ? <div className="text-xs text-crimson">{memError}</div> : null}
            </form>

            {memoriesQuery.isLoading ? (
              <p className="text-xs text-graphite">Loading memories...</p>
            ) : (memoriesQuery.data?.length ?? 0) === 0 ? (
              <p className="text-xs text-graphite">
                No memories stored yet. Add preferences or key decisions for Smiley to retrieve.
              </p>
            ) : (
              <ul className="divide-y divide-rule">
                {memoriesQuery.data?.map((mem) => (
                  <li key={mem.id} className="py-2.5 flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="text-xs font-medium text-ink">{mem.title}</span>
                        <span className="rounded bg-stone px-1.5 py-0.5 text-[10px] uppercase text-graphite">
                          {mem.source_type}
                        </span>
                      </div>
                      <p className="mt-0.5 text-xs text-graphite">{mem.content}</p>
                    </div>
                    <button
                      type="button"
                      onClick={() => deleteMemMutation.mutate(mem.id)}
                      aria-label={`Delete memory "${mem.title}"`}
                      className="rounded p-1 text-ash hover:bg-crimson-tint hover:text-crimson"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="lg:col-span-5 rounded-lg border border-rule bg-surface p-5 space-y-4">
            <h2 className="font-editorial text-lg font-normal text-ink border-b border-rule pb-3">
              AI Token Usage
            </h2>
            {usageQuery.isLoading ? (
              <p className="text-xs text-graphite">Loading usage...</p>
            ) : (
              <div className="grid grid-cols-2 gap-3 text-xs">
                <div className="rounded border border-rule bg-paper p-3">
                  <div className="text-ash">Requests</div>
                  <div className="mt-1 text-lg font-medium text-ink tabular-nums">
                    {usageQuery.data?.total_requests ?? 0}
                  </div>
                </div>
                <div className="rounded border border-rule bg-paper p-3">
                  <div className="text-ash">Total tokens</div>
                  <div className="mt-1 text-lg font-medium text-ink tabular-nums">
                    {usageQuery.data?.total_tokens ?? 0}
                  </div>
                </div>
              </div>
            )}
          </section>
        </div>
      ) : null}

      {/* Computer Control (Local Windows Desktop Agent) */}
      {healthQuery.isSuccess ? (
        <section className="rounded-lg border border-rule bg-surface p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-rule pb-3">
            <div className="flex items-center gap-2">
              <Monitor className="h-4 w-4 text-forest" />
              <h2 className="font-editorial text-lg font-normal text-ink">
                Computer Control (Windows Desktop Agent)
              </h2>
            </div>
            <div className="flex items-center gap-2">
              {desktopQuery.data?.agents.some((a) => a.online) ? (
                <span className="rounded bg-forest-tint px-2 py-0.5 text-[11px] font-medium text-forest">
                  Agent online
                </span>
              ) : (
                <span className="rounded bg-stone px-2 py-0.5 text-[11px] font-medium text-graphite">
                  Agent offline
                </span>
              )}
              <button
                type="button"
                disabled={stopDesktopMutation.isPending}
                onClick={() => stopDesktopMutation.mutate()}
                className="inline-flex items-center gap-1 rounded border border-crimson/30 bg-crimson-tint px-2.5 py-1 text-[11px] font-medium text-crimson"
              >
                <Square className="h-3 w-3" /> Stop all
              </button>
            </div>
          </div>

          <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
            <input
              value={deviceName}
              onChange={(e) => setDeviceName(e.target.value)}
              placeholder="Device name (e.g., Windows-Laptop)"
              className="rounded-md border border-rule bg-paper px-3 py-1.5 text-xs text-ink focus:border-forest focus:bg-surface focus:outline-none"
            />
            <button
              type="button"
              disabled={!deviceName.trim() || pairMutation.isPending}
              onClick={() => pairMutation.mutate(deviceName.trim())}
              className="rounded-md bg-forest px-3 py-1.5 text-xs font-medium text-white hover:bg-forest-soft disabled:opacity-50"
            >
              {pairMutation.isPending ? "Pairing..." : "Pair Desktop Agent"}
            </button>
          </div>

          {pairedCreds ? (
            <div className="rounded border border-forest/25 bg-forest-tint/50 p-3 text-xs space-y-1">
              <div className="font-medium text-forest">
                Copy these one-time credentials into desktop_agent/.env:
              </div>
              <pre className="font-mono text-[11px] text-ink overflow-x-auto">
                {`SMILEY_AGENT_ID=${pairedCreds.agent_id}\nSMILEY_AGENT_TOKEN=${pairedCreds.agent_token}`}
              </pre>
            </div>
          ) : null}

          {desktopQuery.data?.agents.length ? (
            <div className="space-y-2 text-xs">
              {desktopQuery.data.agents.map((ag) => (
                <div key={ag.id} className="rounded border border-rule bg-paper p-3 flex flex-wrap justify-between gap-2">
                  <div>
                    <strong className="text-ink">{ag.device_name}</strong>{" "}
                    <span className="text-ash">({ag.status})</span>
                    {ag.capabilities.apps?.length ? (
                      <div className="text-[11px] text-graphite mt-0.5">
                        Apps: {ag.capabilities.apps.join(", ")} • Browser: {ag.capabilities.browser || "playwright"}
                      </div>
                    ) : null}
                  </div>
                  {ag.current_operation ? (
                    <span className="text-forest font-medium">{ag.current_operation}</span>
                  ) : null}
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-graphite">
              No desktop agent paired yet. See <code className="font-mono">desktop_agent/README.md</code>.
            </p>
          )}
        </section>
      ) : null}

      {/* M5 Expanded Integrations: GitHub & WhatsApp Business */}
      {healthQuery.isSuccess ? (
        <div className="grid gap-4 md:grid-cols-2">
          <section className="rounded-lg border border-rule bg-surface p-5 space-y-3">
            <div className="flex items-center gap-2 text-sm font-medium text-ink">
              <GitBranch className="h-4 w-4 text-forest" />
              <span>GitHub Project Monitor</span>
            </div>
            <div className="flex gap-2">
              <input
                value={repoInput}
                onChange={(e) => setRepoInput(e.target.value)}
                placeholder="owner/repo"
                className="flex-1 rounded-md border border-rule bg-paper px-3 py-1.5 text-xs text-ink focus:border-forest focus:bg-surface focus:outline-none"
              />
              <button
                type="button"
                onClick={() => {
                  const [owner, repo] = repoInput.split("/").map((s) => s.trim());
                  if (owner && repo) setActiveRepo({ owner, repo });
                }}
                className="rounded-md bg-forest px-3 py-1.5 text-xs font-medium text-white hover:bg-forest-soft"
              >
                Inspect
              </button>
            </div>
            {githubQuery.isLoading ? (
              <p className="text-xs text-graphite">Fetching repository...</p>
            ) : githubQuery.isError ? (
              <p className="text-xs text-crimson">
                {githubQuery.error instanceof Error ? githubQuery.error.message : "Failed to fetch repo."}
              </p>
            ) : githubQuery.data ? (
              <div className="text-xs space-y-1.5">
                <div className="font-medium text-ink">
                  {githubQuery.data.full_name} •{" "}
                  <span className="tabular-nums text-graphite">
                    {githubQuery.data.open_issues_count} open issues
                  </span>
                </div>
                <ul className="space-y-1 text-[11px] text-graphite">
                  {githubQuery.data.recent_issues.slice(0, 4).map((iss) => (
                    <li key={iss.number} className="truncate">
                      #{iss.number} {iss.title}
                    </li>
                  ))}
                </ul>
              </div>
            ) : (
              <p className="text-xs text-graphite">Enter owner/repo to monitor open issues and PRs.</p>
            )}
          </section>

          <section className="rounded-lg border border-rule bg-surface p-5 space-y-2">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm font-medium text-ink">
                <MessageCircle className="h-4 w-4 text-forest" />
                <span>WhatsApp Business Platform</span>
              </div>
              <span
                className={[
                  "rounded px-2 py-0.5 text-[11px] font-medium",
                  whatsappQuery.data?.configured
                    ? "bg-forest-tint text-forest"
                    : "bg-stone text-graphite",
                ].join(" ")}
              >
                {whatsappQuery.data?.configured ? "Configured" : "Not configured"}
              </span>
            </div>
            <p className="text-xs text-graphite leading-relaxed">
              {whatsappQuery.data?.message ??
                "Official Meta Cloud API integration; all outbound messages require approval."}
            </p>
          </section>
        </div>
      ) : null}

      <div className="grid gap-4 md:grid-cols-2">
        <section className="rounded-lg border border-rule bg-surface p-5 space-y-3 md:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm font-medium text-ink">
              <Link2 className="h-4 w-4 text-forest" />
              <span>Google Account (Gmail &amp; Calendar)</span>
            </div>
            <span
              className={[
                "rounded px-2 py-0.5 text-[11px] font-medium",
                googleQuery.data?.connected
                  ? "bg-forest-tint text-forest"
                  : googleQuery.data?.oauth_configured
                    ? "bg-ochre-tint text-ochre"
                    : "bg-stone text-graphite",
              ].join(" ")}
            >
              {googleQuery.isLoading
                ? "Checking..."
                : googleQuery.data?.connected
                  ? `Connected (${googleQuery.data.account_email ?? "Google"})`
                  : googleQuery.data?.oauth_configured
                    ? "Ready to connect"
                    : "OAuth not configured"}
            </span>
          </div>

          <p className="text-xs text-graphite">
            {googleQuery.data?.connected
              ? "Gmail (read/compose) and Google Calendar (read) are linked. Emails are only sent after your explicit approval."
              : googleQuery.data?.oauth_configured
                ? "Connect your Google account to sync Gmail messages and Google Calendar events."
                : "Add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET to backend/.env to enable Google OAuth."}
          </p>

          {googleError ? <div className="text-xs text-crimson">{googleError}</div> : null}
          {googleNotice ? <div className="text-xs text-forest">{googleNotice}</div> : null}

          {googleQuery.data?.accounts && googleQuery.data.accounts.length > 0 ? (
            <ul className="divide-y divide-rule rounded border border-rule bg-paper">
              {googleQuery.data.accounts.map((acct) => (
                <li key={acct.id} className="p-3 flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div>
                    <div className="font-medium text-ink">
                      {acct.account_email || "Google Account"}{" "}
                      {acct.account_label ? (
                        <span className="text-ash">({acct.account_label})</span>
                      ) : null}
                    </div>
                    <div className="text-[11px] text-graphite">
                      Services: {acct.services.join(", ")} • Status: {acct.status}
                      {acct.last_synced_at
                        ? ` • Synced ${new Date(acct.last_synced_at).toLocaleString()}`
                        : ""}
                    </div>
                    {acct.sync_error ? (
                      <div className="text-[11px] text-crimson mt-0.5">{acct.sync_error}</div>
                    ) : null}
                  </div>
                  {acct.connected ? (
                    <button
                      type="button"
                      disabled={disconnectAccountMutation.isPending}
                      onClick={() => disconnectAccountMutation.mutate(acct.id)}
                      className="inline-flex items-center gap-1 rounded border border-rule bg-surface px-2.5 py-1 text-[11px] font-medium text-crimson hover:bg-crimson-tint disabled:opacity-50"
                    >
                      <Unlink className="h-3 w-3" /> Disconnect
                    </button>
                  ) : null}
                </li>
              ))}
            </ul>
          ) : null}

          <div className="flex flex-wrap items-center gap-3 pt-1">
            <div className="flex items-center gap-2 text-xs text-graphite">
              {(["gmail", "calendar", "drive"] as const).map((svc) => (
                <label key={svc} className="inline-flex items-center gap-1 capitalize cursor-pointer">
                  <input
                    type="checkbox"
                    checked={selectedServices.includes(svc)}
                    onChange={(e) =>
                      setSelectedServices((prev) =>
                        e.target.checked ? [...prev, svc] : prev.filter((s) => s !== svc)
                      )
                    }
                  />
                  <span>{svc}</span>
                </label>
              ))}
            </div>
            <button
              type="button"
              disabled={!googleQuery.data?.oauth_configured || selectedServices.length === 0}
              onClick={() => void handleConnectGoogle()}
              className="inline-flex items-center gap-1.5 rounded-md bg-forest px-3 py-1.5 text-xs font-medium text-white hover:bg-forest-soft disabled:opacity-50"
            >
              <Link2 className="h-3.5 w-3.5" />
              <span>
                {googleQuery.data?.connected ? "Connect another Google account" : "Connect Google"}
              </span>
            </button>
          </div>
        </section>

        <section className="rounded-lg border border-rule bg-surface p-5 space-y-2">
          <div className="flex items-center gap-2 text-sm font-medium text-ink">
            <ShieldCheck className="h-4 w-4 text-forest" />
            <span>Autonomy Model: Approval-Based</span>
          </div>
          <p className="text-xs text-graphite leading-relaxed">
            Smiley can organise tasks, analyse projects, and draft replies internally, but never
            sends emails, deletes records, or accepts commitments without your explicit approval for
            the exact action.
          </p>
        </section>

        <section className="rounded-lg border border-rule bg-surface p-5 space-y-2">
          <div className="flex items-center gap-2 text-sm font-medium text-ink">
            <Lock className="h-4 w-4 text-forest" />
            <span>Data Isolation &amp; Key Security</span>
          </div>
          <p className="text-xs text-graphite leading-relaxed">
            All database tables are protected by Supabase Row Level Security. AI provider keys
            remain strictly server-side in <code className="font-mono">backend/.env</code>.
          </p>
        </section>
      </div>
    </div>
  );
}

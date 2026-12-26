import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { CheckCircle2, Plug, RefreshCw, ShieldAlert } from "lucide-react";
import { PageHeader } from "../components/ui/PageHeader";
import { fetchHubConnectorsApi, testHubConnectorApi } from "../lib/api";

export function IntegrationsPage() {
  const connectorsQuery = useQuery({
    queryKey: ["hub-connectors"],
    queryFn: fetchHubConnectorsApi,
  });

  const [testResults, setTestResults] = useState<Record<string, { ok: boolean; detail: string }>>({});

  const testMutation = useMutation({
    mutationFn: testHubConnectorApi,
    onSuccess: (res) => {
      setTestResults((prev) => ({ ...prev, [res.provider_id]: { ok: res.ok, detail: res.detail } }));
    },
  });

  return (
    <div className="space-y-6">
      <PageHeader
        meta="Universal Integration Hub"
        title="Connected Services & Capabilities"
        subtitle="Capability discovery, multi-account health, least-privilege scopes, and live connection checks."
      />

      {connectorsQuery.isLoading ? (
        <div className="text-sm text-graphite">Discovering connectors...</div>
      ) : null}

      <div className="grid gap-4 md:grid-cols-2">
        {(connectorsQuery.data ?? []).map((c) => {
          const testRes = testResults[c.provider_id];
          return (
            <div
              key={c.provider_id}
              className="rounded-lg border border-rule bg-surface p-5 space-y-3"
            >
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <Plug className="h-4 w-4 text-forest-soft" />
                    <h2 className="font-editorial text-lg text-ink">{c.display_name}</h2>
                  </div>
                  <p className="mt-1 text-xs text-graphite">{c.status_message}</p>
                </div>
                <span
                  className={[
                    "rounded px-2 py-0.5 font-mono text-[10.5px] uppercase",
                    c.status === "connected" || c.status === "configured"
                      ? "bg-forest-tint text-forest-soft"
                      : c.status === "planned"
                        ? "bg-stone text-ash"
                        : "bg-ochre-tint text-ochre",
                  ].join(" ")}
                >
                  {c.status}
                </span>
              </div>

              {c.capabilities.length > 0 ? (
                <div className="flex flex-wrap gap-1.5">
                  {c.capabilities.map((cap) => (
                    <span
                      key={cap.id}
                      className="rounded border border-rule bg-paper px-2 py-0.5 font-mono text-[10.5px] text-graphite"
                    >
                      {cap.category} · {cap.label}
                    </span>
                  ))}
                </div>
              ) : null}

              {c.accounts.length > 0 ? (
                <div className="space-y-1 border-t border-rule pt-2 text-xs">
                  {c.accounts.map((a) => (
                    <div key={a.id} className="flex items-center justify-between text-ink">
                      <span>{a.identity}</span>
                      <span className="font-mono text-[10.5px] text-graphite">{a.status}</span>
                    </div>
                  ))}
                </div>
              ) : null}

              {c.auth_type !== "planned" ? (
                <div className="flex items-center justify-between gap-2 pt-1">
                  <button
                    type="button"
                    disabled={testMutation.isPending}
                    onClick={() => testMutation.mutate(c.provider_id)}
                    className="inline-flex items-center gap-1.5 rounded border border-rule bg-paper px-3 py-1.5 text-xs font-medium text-ink hover:border-forest-soft transition-colors"
                  >
                    <RefreshCw className="h-3.5 w-3.5" /> Test connection
                  </button>
                  {testRes ? (
                    <span
                      className={`inline-flex items-center gap-1 text-[11px] ${
                        testRes.ok ? "text-forest-soft" : "text-ochre"
                      }`}
                    >
                      {testRes.ok ? <CheckCircle2 className="h-3.5 w-3.5" /> : <ShieldAlert className="h-3.5 w-3.5" />}
                      {testRes.detail}
                    </span>
                  ) : null}
                </div>
              ) : null}
            </div>
          );
        })}
      </div>
    </div>
  );
}

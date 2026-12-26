import { useQuery } from "@tanstack/react-query";
import { fetchBackendHealth, retryTransient } from "./api";

export type ConnectionState = "connecting" | "online" | "offline" | "reconnecting";

/** Single source of truth for whether the API is reachable (public /health check). */
export function useBackendHealth() {
  const query = useQuery({
    queryKey: ["backend-health"],
    queryFn: fetchBackendHealth,
    retry: retryTransient,
    retryDelay: (attempt) => Math.min(2000 * 2 ** attempt, 15_000),
    // Poll faster while down so the app recovers without a page reload.
    refetchInterval: (q) => (q.state.status === "error" ? 10_000 : 60_000),
    refetchOnWindowFocus: "always",
    refetchOnReconnect: "always",
  });

  const failedBefore = query.failureCount > 0 || query.errorUpdateCount > 0;
  let state: ConnectionState;
  if (query.isSuccess) state = "online";
  else if (query.isFetching) state = failedBefore ? "reconnecting" : "connecting";
  else state = "offline";

  return { query, state };
}

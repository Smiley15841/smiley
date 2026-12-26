import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Music, Plus, Search, Trash2, Youtube } from "lucide-react";
import { PageHeader } from "../components/ui/PageHeader";
import {
  addLearningQueueApi,
  fetchLearningQueueApi,
  removeLearningQueueApi,
  searchSpotifyApi,
  searchYouTubeApi,
} from "../lib/api";

export function MediaPage() {
  const qc = useQueryClient();
  const [ytQuery, setYtQuery] = useState("");
  const [spQuery, setSpQuery] = useState("");
  const [ytResults, setYtResults] = useState<Array<{ video_id: string; title: string; channel: string; url: string }>>([]);
  const [spResults, setSpResults] = useState<Array<{ id: string; name: string; artists: string; url: string | null }>>([]);
  const [error, setError] = useState<string | null>(null);

  const queueQuery = useQuery({
    queryKey: ["learning-queue"],
    queryFn: fetchLearningQueueApi,
  });

  const addMutation = useMutation({
    mutationFn: addLearningQueueApi,
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["learning-queue"] }),
  });

  const delMutation = useMutation({
    mutationFn: removeLearningQueueApi,
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["learning-queue"] }),
  });

  const handleYouTubeSearch = async (e: FormEvent) => {
    e.preventDefault();
    if (!ytQuery.trim()) return;
    setError(null);
    try {
      setYtResults(await searchYouTubeApi(ytQuery.trim()));
    } catch (err) {
      setError(err instanceof Error ? err.message : "YouTube search failed.");
    }
  };

  const handleSpotifySearch = async (e: FormEvent) => {
    e.preventDefault();
    if (!spQuery.trim()) return;
    setError(null);
    try {
      setSpResults(await searchSpotifyApi(spQuery.trim()));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Spotify search failed.");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        meta="Media & Learning"
        title="YouTube, Spotify & Study Queue"
        subtitle="Discover practical video lessons, focus audio, and organize your persistent learning queue."
      />

      {error ? (
        <div role="alert" className="rounded-md border border-crimson/40 bg-crimson-tint px-4 py-2.5 text-xs text-crimson">
          {error}
        </div>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-lg border border-rule bg-surface p-5 space-y-4">
          <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-[0.1em] text-forest-soft">
            <Youtube className="h-4 w-4" />
            <span>YouTube Educational Discovery</span>
          </div>
          <form onSubmit={handleYouTubeSearch} className="flex gap-2">
            <input
              type="text"
              value={ytQuery}
              onChange={(e) => setYtQuery(e.target.value)}
              placeholder="e.g., Python decorators practical lesson"
              className="flex-1 rounded-md border border-rule bg-paper px-3 py-2 text-sm text-ink placeholder:text-ash focus:border-forest-soft focus:outline-none"
            />
            <button
              type="submit"
              className="inline-flex items-center gap-1.5 rounded-md bg-forest px-3.5 py-2 text-xs font-medium text-white"
            >
              <Search className="h-3.5 w-3.5" /> Search
            </button>
          </form>
          <div className="space-y-2">
            {ytResults.map((v) => (
              <div key={v.video_id} className="flex items-center justify-between gap-3 rounded border border-rule bg-paper p-3 text-xs">
                <div className="min-w-0">
                  <a href={v.url} target="_blank" rel="noreferrer" className="font-medium text-ink hover:text-forest-soft line-clamp-1">
                    {v.title}
                  </a>
                  <div className="text-ash">{v.channel}</div>
                </div>
                <button
                  type="button"
                  onClick={() => addMutation.mutate({ title: v.title, url: v.url, source: "youtube", topic: ytQuery })}
                  className="inline-flex shrink-0 items-center gap-1 rounded border border-rule bg-surface px-2.5 py-1 text-[11px] text-forest-soft"
                >
                  <Plus className="h-3 w-3" /> Queue
                </button>
              </div>
            ))}
          </div>
        </section>

        <section className="rounded-lg border border-rule bg-surface p-5 space-y-4">
          <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-[0.1em] text-ochre">
            <Music className="h-4 w-4" />
            <span>Spotify Focus Search</span>
          </div>
          <form onSubmit={handleSpotifySearch} className="flex gap-2">
            <input
              type="text"
              value={spQuery}
              onChange={(e) => setSpQuery(e.target.value)}
              placeholder="e.g., deep focus instrumental"
              className="flex-1 rounded-md border border-rule bg-paper px-3 py-2 text-sm text-ink placeholder:text-ash focus:border-forest-soft focus:outline-none"
            />
            <button
              type="submit"
              className="inline-flex items-center gap-1.5 rounded-md bg-forest px-3.5 py-2 text-xs font-medium text-white"
            >
              <Search className="h-3.5 w-3.5" /> Search
            </button>
          </form>
          <div className="space-y-2">
            {spResults.map((t) => (
              <div key={t.id} className="flex items-center justify-between gap-3 rounded border border-rule bg-paper p-3 text-xs">
                <div className="min-w-0">
                  <div className="font-medium text-ink truncate">{t.name}</div>
                  <div className="text-ash truncate">{t.artists}</div>
                </div>
                {t.url ? (
                  <a href={t.url} target="_blank" rel="noreferrer" className="text-forest-soft hover:underline shrink-0">
                    Open
                  </a>
                ) : null}
              </div>
            ))}
          </div>
        </section>
      </div>

      <section className="rounded-lg border border-rule bg-surface p-5 space-y-3">
        <h2 className="font-editorial text-lg text-ink">Learning Queue</h2>
        {(queueQuery.data ?? []).length === 0 ? (
          <p className="text-xs text-graphite">No queued study media yet. Search YouTube above or ask Smiley to build a queue.</p>
        ) : (
          <div className="space-y-2">
            {(queueQuery.data ?? []).map((item) => (
              <div key={item.id} className="flex items-center justify-between gap-3 rounded border border-rule bg-paper p-3 text-xs">
                <div className="min-w-0">
                  <a href={item.url} target="_blank" rel="noreferrer" className="font-medium text-ink hover:text-forest-soft">
                    {item.title}
                  </a>
                  {item.topic ? <span className="ml-2 font-mono text-[10.5px] text-ochre">{item.topic}</span> : null}
                </div>
                <button
                  type="button"
                  onClick={() => delMutation.mutate(item.id)}
                  className="text-crimson hover:opacity-80"
                  aria-label="Remove from queue"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

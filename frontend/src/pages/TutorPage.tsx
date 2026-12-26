import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, FileText, FolderOpen, GraduationCap, Plus, Save, Sparkles } from "lucide-react";
import { PageHeader } from "../components/ui/PageHeader";
import { PreviewTag } from "../components/ui/PreviewTag";
import { useWorkspace } from "../context/WorkspaceContext";
import {
  browseDriveFilesApi,
  createTutorUnitApi,
  fetchGoogleStatus,
  fetchIndexedDocumentsApi,
  fetchTutorUnitsApi,
  indexDriveFileApi,
  proposeDriveDocApi,
  quizTutorUnitApi,
  teachTutorUnitApi,
} from "../lib/api";

export function TutorPage() {
  const { isLiveBackend, connectionLabel } = useWorkspace();
  const queryClient = useQueryClient();
  const [driveSearch, setDriveSearch] = useState("");
  const [unitTitle, setUnitTitle] = useState("");
  const [unitTopics, setUnitTopics] = useState("");
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);
  const [activeUnitId, setActiveUnitId] = useState<string | null>(null);
  const [question, setQuestion] = useState("");
  const [notice, setNotice] = useState<string | null>(null);

  const googleQuery = useQuery({
    queryKey: ["google-status"],
    queryFn: fetchGoogleStatus,
    enabled: isLiveBackend,
    retry: false,
  });

  const driveAccount = (googleQuery.data?.accounts ?? []).find(
    (a) => a.connected && a.services.includes("drive")
  );

  const driveFilesQuery = useQuery({
    queryKey: ["drive-files", driveAccount?.id, driveSearch],
    queryFn: () => browseDriveFilesApi(driveAccount?.id, driveSearch),
    enabled: Boolean(isLiveBackend && driveAccount),
    retry: false,
  });

  const indexedDocsQuery = useQuery({
    queryKey: ["drive-indexed-docs"],
    queryFn: fetchIndexedDocumentsApi,
    enabled: isLiveBackend,
    retry: false,
  });

  const unitsQuery = useQuery({
    queryKey: ["tutor-units"],
    queryFn: fetchTutorUnitsApi,
    enabled: isLiveBackend,
    retry: false,
  });

  const indexMutation = useMutation({
    mutationFn: indexDriveFileApi,
    onSuccess: (res) => {
      setNotice(`Indexed document (${res.chunks_count} chunks).`);
      void queryClient.invalidateQueries({ queryKey: ["drive-indexed-docs"] });
    },
  });

  const createUnitMutation = useMutation({
    mutationFn: createTutorUnitApi,
    onSuccess: (created) => {
      setUnitTitle("");
      setUnitTopics("");
      setSelectedDocIds([]);
      setActiveUnitId(created.id);
      void queryClient.invalidateQueries({ queryKey: ["tutor-units"] });
    },
  });

  const teachMutation = useMutation({
    mutationFn: ({ unitId, q, advance }: { unitId: string; q?: string; advance?: boolean }) =>
      teachTutorUnitApi(unitId, { question: q, advance_topic: advance }),
  });

  const quizMutation = useMutation({
    mutationFn: quizTutorUnitApi,
  });

  const saveDocMutation = useMutation({
    mutationFn: proposeDriveDocApi,
    onSuccess: () => {
      setNotice("Revision guide queued in Approvals before saving to Google Drive.");
      void queryClient.invalidateQueries({ queryKey: ["approvals"] });
    },
  });

  const handleCreateUnit = (e: FormEvent) => {
    e.preventDefault();
    if (!unitTitle.trim()) return;
    const topics = unitTopics
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    createUnitMutation.mutate({
      title: unitTitle.trim(),
      document_ids: selectedDocIds,
      topics: topics.length ? topics : [unitTitle.trim()],
    });
  };

  return (
    <div className="space-y-6">
      <PageHeader
        meta="Google Drive & Learning"
        title="Personal AI Tutor"
        subtitle="Index Google Drive lecture notes, learn one topic at a time with citations, and take CAT quizzes."
        actions={<PreviewTag live={Boolean(driveAccount)} label={isLiveBackend ? "Drive not authorised" : connectionLabel} />}
      />

      {notice ? (
        <div role="status" className="rounded-md border border-forest/25 bg-forest-tint px-4 py-2.5 text-xs text-forest">
          {notice}
        </div>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left: Drive Browser & Indexed Docs */}
        <section className="lg:col-span-5 space-y-4">
          <div className="rounded-lg border border-rule bg-surface p-5 space-y-3">
            <div className="flex items-center gap-2 text-sm font-medium text-ink">
              <FolderOpen className="h-4 w-4 text-forest" />
              <span>Google Drive Files</span>
            </div>
            {!driveAccount ? (
              <p className="text-xs text-graphite">
                Connect a Google account with the <strong>Drive</strong> service checked in Settings to browse and index notes.
              </p>
            ) : (
              <>
                <input
                  value={driveSearch}
                  onChange={(e) => setDriveSearch(e.target.value)}
                  placeholder="Search Drive files..."
                  className="w-full rounded-md border border-rule bg-paper px-3 py-1.5 text-xs text-ink focus:border-forest focus:outline-none"
                />
                <ul className="divide-y divide-rule max-h-56 overflow-y-auto">
                  {(driveFilesQuery.data ?? []).map((f) => (
                    <li key={f.id} className="py-2 flex items-center justify-between gap-2 text-xs">
                      <span className="truncate text-ink">{f.name}</span>
                      <button
                        type="button"
                        disabled={indexMutation.isPending}
                        onClick={() =>
                          indexMutation.mutate({
                            integration_id: driveAccount.id,
                            external_file_id: f.id,
                            name: f.name,
                            mime_type: f.mimeType,
                            web_view_link: f.webViewLink,
                            modified_time: f.modifiedTime,
                          })
                        }
                        className="shrink-0 rounded border border-rule bg-paper px-2 py-0.5 text-[11px] font-medium text-forest hover:bg-forest-tint"
                      >
                        Index
                      </button>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </div>

          <div className="rounded-lg border border-rule bg-surface p-5 space-y-3">
            <div className="flex items-center gap-2 text-sm font-medium text-ink">
              <FileText className="h-4 w-4 text-forest" />
              <span>Indexed Study Materials ({indexedDocsQuery.data?.length ?? 0})</span>
            </div>
            {(indexedDocsQuery.data ?? []).length === 0 ? (
              <p className="text-xs text-graphite">No documents indexed yet.</p>
            ) : (
              <ul className="space-y-1.5 text-xs">
                {(indexedDocsQuery.data ?? []).map((doc) => (
                  <li key={doc.id} className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={selectedDocIds.includes(doc.id)}
                      onChange={(e) =>
                        setSelectedDocIds((prev) =>
                          e.target.checked ? [...prev, doc.id] : prev.filter((id) => id !== doc.id)
                        )
                      }
                    />
                    <span className="truncate text-ink">{doc.name}</span>
                  </li>
                ))}
              </ul>
            )}

            {isLiveBackend ? (
              <form onSubmit={handleCreateUnit} className="border-t border-rule pt-3 space-y-2">
                <div className="text-xs font-medium text-ink">Create Study Unit</div>
                <input
                  value={unitTitle}
                  onChange={(e) => setUnitTitle(e.target.value)}
                  placeholder="Unit title (e.g., Java Concurrency)"
                  className="w-full rounded-md border border-rule bg-paper px-3 py-1.5 text-xs"
                />
                <input
                  value={unitTopics}
                  onChange={(e) => setUnitTopics(e.target.value)}
                  placeholder="Topics (comma-separated)"
                  className="w-full rounded-md border border-rule bg-paper px-3 py-1.5 text-xs"
                />
                <button
                  type="submit"
                  disabled={!unitTitle.trim() || createUnitMutation.isPending}
                  className="inline-flex items-center gap-1 rounded-md bg-forest px-3 py-1.5 text-xs font-medium text-white hover:bg-forest-soft disabled:opacity-50"
                >
                  <Plus className="h-3.5 w-3.5" /> Create unit
                </button>
              </form>
            ) : null}
          </div>
        </section>

        {/* Right: Study Units, Lesson & CAT Quiz */}
        <section className="lg:col-span-7 rounded-lg border border-rule bg-surface p-5 sm:p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-rule pb-3">
            <div className="flex items-center gap-2">
              <GraduationCap className="h-4 w-4 text-forest" />
              <h2 className="font-editorial text-xl font-normal text-ink">Study Session</h2>
            </div>
            <select
              value={activeUnitId ?? ""}
              onChange={(e) => setActiveUnitId(e.target.value || null)}
              className="rounded-md border border-rule bg-paper px-3 py-1 text-xs text-ink"
            >
              <option value="">Select study unit...</option>
              {(unitsQuery.data ?? []).map((u) => (
                <option key={u.id} value={u.id}>
                  {u.title}
                </option>
              ))}
            </select>
          </div>

          {!activeUnitId ? (
            <div className="py-12 text-center text-xs text-graphite space-y-2">
              <BookOpen className="h-5 w-5 text-ash mx-auto" />
              <p>Select or create a study unit to begin a guided lesson or CAT assessment.</p>
            </div>
          ) : (
            <div className="space-y-4">
              <div className="flex flex-wrap gap-2">
                <input
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  placeholder="Optional question on this topic..."
                  className="flex-1 rounded-md border border-rule bg-paper px-3 py-1.5 text-xs"
                />
                <button
                  type="button"
                  disabled={teachMutation.isPending}
                  onClick={() => teachMutation.mutate({ unitId: activeUnitId, q: question || undefined })}
                  className="inline-flex items-center gap-1 rounded-md bg-forest px-3 py-1.5 text-xs font-medium text-white hover:bg-forest-soft disabled:opacity-50"
                >
                  <Sparkles className="h-3.5 w-3.5" /> Teach topic
                </button>
                <button
                  type="button"
                  disabled={teachMutation.isPending}
                  onClick={() => teachMutation.mutate({ unitId: activeUnitId, advance: true })}
                  className="rounded-md border border-rule bg-paper px-3 py-1.5 text-xs font-medium text-ink hover:bg-stone"
                >
                  Next topic
                </button>
                <button
                  type="button"
                  disabled={quizMutation.isPending}
                  onClick={() => quizMutation.mutate(activeUnitId)}
                  className="rounded-md border border-rule bg-paper px-3 py-1.5 text-xs font-medium text-ink hover:bg-stone"
                >
                  CAT Quiz
                </button>
              </div>

              {teachMutation.data ? (
                <div className="rounded-md border border-rule bg-paper p-4 space-y-3">
                  <div className="flex items-center justify-between">
                    <div className="text-xs font-semibold uppercase tracking-[0.08em] text-forest">
                      Topic: {teachMutation.data.topic_title}
                    </div>
                    {driveAccount ? (
                      <button
                        type="button"
                        onClick={() =>
                          saveDocMutation.mutate({
                            integration_id: driveAccount.id,
                            title: `Revision — ${teachMutation.data!.topic_title}`,
                            content: teachMutation.data!.lesson,
                          })
                        }
                        className="inline-flex items-center gap-1 text-[11px] font-medium text-forest hover:underline"
                      >
                        <Save className="h-3 w-3" /> Save to Drive (Approval)
                      </button>
                    ) : null}
                  </div>
                  <p className="text-xs text-ink whitespace-pre-wrap leading-relaxed">
                    {teachMutation.data.lesson}
                  </p>
                  {teachMutation.data.citations.length > 0 ? (
                    <div className="border-t border-rule pt-2 text-[11px] text-graphite">
                      <strong>Sources:</strong>{" "}
                      {teachMutation.data.citations
                        .map((c) => `${c.document_name}${c.heading ? ` (${c.heading})` : ""}${c.page_or_slide ? ` ${c.page_or_slide}` : ""}`)
                        .join(" • ")}
                    </div>
                  ) : null}
                </div>
              ) : null}

              {quizMutation.data ? (
                <div className="rounded-md border border-rule bg-paper p-4 space-y-2">
                  <div className="text-xs font-semibold uppercase tracking-[0.08em] text-ochre">
                    CAT Assessment — {quizMutation.data.unit_title}
                  </div>
                  <ol className="list-decimal pl-4 space-y-2 text-xs text-ink">
                    {quizMutation.data.questions.map((q, i) => (
                      <li key={i}>
                        <div className="font-medium">{q.question}</div>
                        <div className="text-[11px] text-ash">Key points: {q.expected_points}</div>
                      </li>
                    ))}
                  </ol>
                </div>
              ) : null}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

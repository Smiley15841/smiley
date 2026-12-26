import { useRef, useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Check,
  Eye,
  EyeOff,
  Mic,
  MicOff,
  Pause,
  Play,
  Send,
  Square,
  Volume2,
  VolumeX,
  X,
} from "lucide-react";
import { useWorkspace } from "../../context/WorkspaceContext";
import { useVoiceAssistant } from "../../hooks/useVoiceAssistant";
import { SmileyOrb } from "./SmileyOrb";
import {
  approveOperatorPlanApi,
  cancelOperatorTaskApi,
  createOperatorTaskApi,
  fetchOperatorTaskDetailApi,
  fetchOperatorTasksApi,
  pauseOperatorTaskApi,
  resumeOperatorTaskApi,
  sendAssistantCommandApi,
  type ApiToolStep,
} from "../../lib/api";

interface ConversationTurn {
  id: string;
  role: "user" | "assistant";
  content: string;
  steps?: ApiToolStep[];
  approvalIds?: string[];
}

export function CommandCentre({ aiConfigured }: { aiConfigured: boolean }) {
  const { approvals, decideApproval, isLiveBackend } = useWorkspace();
  const queryClient = useQueryClient();
  const [input, setInput] = useState("");
  const [turns, setTurns] = useState<ConversationTurn[]>([]);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [autoSpeak, setAutoSpeak] = useState(false);
  const [executionMode, setExecutionMode] = useState<"visible" | "background">("visible");
  const [operatorMode, setOperatorMode] = useState(true);
  const [activeTaskId, setActiveTaskId] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const tasksListQuery = useQuery({
    queryKey: ["operator-tasks"],
    queryFn: fetchOperatorTasksApi,
    enabled: isLiveBackend,
    retry: false,
  });

  const latestTaskId = activeTaskId ?? tasksListQuery.data?.[0]?.id ?? null;

  const activeTaskQuery = useQuery({
    queryKey: ["operator-task-detail", latestTaskId],
    queryFn: () => fetchOperatorTaskDetailApi(latestTaskId!),
    enabled: isLiveBackend && Boolean(latestTaskId),
    refetchInterval: (q) => {
      const st = q.state.data?.status;
      return st === "EXECUTING" || st === "WAITING_FOR_LOCAL_AGENT" ? 3000 : false;
    },
    retry: false,
  });

  const {
    sttSupported,
    ttsSupported,
    isListening,
    isSpeaking,
    voiceError,
    startListening,
    stopListening,
    speak,
    stopSpeaking,
  } = useVoiceAssistant((transcript) => {
    setInput(transcript);
  });

  const handleStopOperation = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setRunning(false);
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const instruction = input.trim();
    if (!instruction || !isLiveBackend || !aiConfigured || running) return;

    if (isListening) stopListening();
    setError(null);

    const userTurn: ConversationTurn = {
      id: `u-${Date.now()}`,
      role: "user",
      content: instruction,
    };
    const historyPayload = turns.slice(-6).map((t) => ({ role: t.role, content: t.content }));
    setTurns((prev) => [...prev, userTurn]);
    setInput("");
    setRunning(true);

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      if (operatorMode) {
        const opTask = await createOperatorTaskApi({
          instruction,
          execution_mode: executionMode,
          idempotency_key: `cmd-${Date.now()}`,
        });
        setActiveTaskId(opTask.id);
        const summary =
          opTask.final_report ||
          `Task ${opTask.status}: ${opTask.objective} (${opTask.steps?.length ?? 0} step(s))`;
        setTurns((prev) => [
          ...prev,
          { id: `a-${Date.now()}`, role: "assistant", content: summary },
        ]);
        if (autoSpeak) speak(summary);
        await Promise.all([
          queryClient.invalidateQueries({ queryKey: ["operator-tasks"] }),
          queryClient.invalidateQueries({ queryKey: ["operator-task-detail", opTask.id] }),
          queryClient.invalidateQueries({ queryKey: ["approvals"] }),
          queryClient.invalidateQueries({ queryKey: ["activity"] }),
        ]);
      } else {
        const res = await sendAssistantCommandApi(
          { instruction, history: historyPayload },
          controller.signal
        );
        const assistantTurn: ConversationTurn = {
          id: `a-${Date.now()}`,
          role: "assistant",
          content: res.reply,
          steps: res.steps,
          approvalIds: res.approval_ids,
        };
        setTurns((prev) => [...prev, assistantTurn]);
        if (autoSpeak) {
          speak(res.reply);
        }
        await Promise.all([
          queryClient.invalidateQueries({ queryKey: ["projects"] }),
          queryClient.invalidateQueries({ queryKey: ["tasks"] }),
          queryClient.invalidateQueries({ queryKey: ["approvals"] }),
          queryClient.invalidateQueries({ queryKey: ["activity"] }),
          queryClient.invalidateQueries({ queryKey: ["notifications"] }),
          queryClient.invalidateQueries({ queryKey: ["ai-usage"] }),
        ]);
      }
    } catch (err) {
      if ((err as Error).name !== "AbortError") {
        setError(err instanceof Error ? err.message : "Command failed.");
      }
    } finally {
      abortRef.current = null;
      setRunning(false);
    }
  };

  return (
    <section
      aria-label="Smiley Command Centre"
      className="rounded-lg border border-rule bg-surface p-5 sm:p-6 space-y-4 shadow-[0_1px_2px_rgba(20,21,20,0.03)]"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-rule pb-3">
        <SmileyOrb
          state={
            isListening
              ? "listening"
              : running
                ? "thinking"
                : activeTaskQuery.data?.status === "EXECUTING" || activeTaskQuery.data?.status === "WAITING_FOR_LOCAL_AGENT"
                  ? "executing"
                  : activeTaskQuery.data?.status === "AWAITING_TASK_APPROVAL" || activeTaskQuery.data?.status === "AWAITING_ACTION_APPROVAL"
                    ? "awaiting_approval"
                    : isSpeaking
                      ? "speaking"
                      : "idle"
          }
        />

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setOperatorMode((v) => !v)}
            className={[
              "rounded border px-2 py-1 text-[11px] font-medium transition-colors",
              operatorMode
                ? "border-forest/30 bg-forest-tint text-forest"
                : "border-rule bg-paper text-graphite",
            ].join(" ")}
            title="Switch between persistent Operator Task planning and quick chat"
          >
            {operatorMode ? "Operator Plan Mode" : "Quick Command Mode"}
          </button>
          <button
            type="button"
            onClick={() => setExecutionMode((m) => (m === "visible" ? "background" : "visible"))}
            className="inline-flex items-center gap-1 rounded border border-rule bg-paper px-2 py-1 text-[11px] font-medium text-graphite hover:text-ink"
            title="Default Visible mode lets you watch Windows/browser actions; Background mode runs headless where supported"
          >
            {executionMode === "visible" ? <Eye className="h-3 w-3 text-forest" /> : <EyeOff className="h-3 w-3" />}
            <span>{executionMode === "visible" ? "Visible" : "Background"}</span>
          </button>
          {ttsSupported ? (
            <button
              type="button"
              onClick={() => {
                if (isSpeaking) stopSpeaking();
                setAutoSpeak((v) => !v);
              }}
              className={[
                "inline-flex items-center gap-1 rounded border px-2 py-1 text-[11px] font-medium transition-colors",
                autoSpeak
                  ? "border-forest/30 bg-forest-tint text-forest"
                  : "border-rule bg-paper text-graphite hover:text-ink",
              ].join(" ")}
              title="Toggle spoken responses"
            >
              {autoSpeak ? <Volume2 className="h-3 w-3" /> : <VolumeX className="h-3 w-3" />}
              <span>{autoSpeak ? "Voice replies on" : "Voice replies off"}</span>
            </button>
          ) : null}
          {isSpeaking ? (
            <button
              type="button"
              onClick={stopSpeaking}
              className="rounded border border-crimson/30 bg-crimson-tint px-2 py-1 text-[11px] font-medium text-crimson"
            >
              Stop audio
            </button>
          ) : null}
        </div>
      </div>

      {activeTaskQuery.data ? (
        <div className="rounded-md border border-rule bg-paper p-3.5 space-y-2.5 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <span className="font-mono text-[10.5px] uppercase tracking-[0.08em] text-forest">
                {activeTaskQuery.data.status} · {activeTaskQuery.data.execution_mode}
              </span>
              <p className="font-medium text-ink">{activeTaskQuery.data.objective}</p>
            </div>
            <div className="flex items-center gap-1.5">
              {activeTaskQuery.data.status === "AWAITING_TASK_APPROVAL" ? (
                <button
                  type="button"
                  onClick={() =>
                    void approveOperatorPlanApi(activeTaskQuery.data.id).then(() =>
                      queryClient.invalidateQueries({ queryKey: ["operator-task-detail", activeTaskQuery.data.id] })
                    )
                  }
                  className="inline-flex items-center gap-1 rounded bg-forest px-2.5 py-1 text-[11px] font-medium text-white"
                >
                  <Check className="h-3 w-3" /> Approve Plan
                </button>
              ) : null}
              {activeTaskQuery.data.status === "PAUSED" ? (
                <button
                  type="button"
                  onClick={() =>
                    void resumeOperatorTaskApi(activeTaskQuery.data.id).then(() =>
                      queryClient.invalidateQueries({ queryKey: ["operator-task-detail", activeTaskQuery.data.id] })
                    )
                  }
                  className="inline-flex items-center gap-1 rounded bg-forest px-2.5 py-1 text-[11px] font-medium text-white"
                >
                  <Play className="h-3 w-3" /> Resume
                </button>
              ) : activeTaskQuery.data.status === "EXECUTING" || activeTaskQuery.data.status === "WAITING_FOR_LOCAL_AGENT" ? (
                <button
                  type="button"
                  onClick={() =>
                    void pauseOperatorTaskApi(activeTaskQuery.data.id).then(() =>
                      queryClient.invalidateQueries({ queryKey: ["operator-task-detail", activeTaskQuery.data.id] })
                    )
                  }
                  className="inline-flex items-center gap-1 rounded border border-rule bg-surface px-2 py-1 text-[11px] text-graphite"
                >
                  <Pause className="h-3 w-3" /> Pause
                </button>
              ) : null}
              {activeTaskQuery.data.status !== "COMPLETED" && activeTaskQuery.data.status !== "CANCELLED" ? (
                <button
                  type="button"
                  onClick={() =>
                    void cancelOperatorTaskApi(activeTaskQuery.data.id).then(() =>
                      queryClient.invalidateQueries({ queryKey: ["operator-task-detail", activeTaskQuery.data.id] })
                    )
                  }
                  className="inline-flex items-center gap-1 rounded border border-crimson/30 bg-crimson-tint px-2 py-1 text-[11px] text-crimson"
                >
                  <Square className="h-3 w-3" /> Cancel
                </button>
              ) : null}
            </div>
          </div>
          {activeTaskQuery.data.steps && activeTaskQuery.data.steps.length > 0 ? (
            <div className="space-y-1 border-t border-rule pt-2">
              {activeTaskQuery.data.steps.map((st) => (
                <div key={st.id} className="flex items-center justify-between gap-2 text-[11px]">
                  <span className="text-ink">
                    <span className="font-mono text-ash mr-1.5">[{st.environment}]</span>
                    {st.title}
                  </span>
                  <span className="font-mono text-[10.5px] text-graphite">{st.status}</span>
                </div>
              ))}
            </div>
          ) : null}
        </div>
      ) : null}

      {turns.length > 0 ? (
        <div className="space-y-3 max-h-80 overflow-y-auto pr-1">
          {turns.map((turn) => (
            <div
              key={turn.id}
              className={[
                "rounded-md p-3.5 text-xs space-y-2",
                turn.role === "user"
                  ? "bg-stone/60 border border-rule text-ink"
                  : "bg-paper border border-rule text-ink",
              ].join(" ")}
            >
              <div className="flex items-center justify-between text-[10.5px] uppercase tracking-[0.08em] text-ash">
                <span>{turn.role === "user" ? "You" : "Smiley"}</span>
                {turn.role === "assistant" && ttsSupported ? (
                  <button
                    type="button"
                    onClick={() => speak(turn.content)}
                    className="text-forest hover:underline inline-flex items-center gap-1"
                  >
                    <Volume2 className="h-3 w-3" /> Read aloud
                  </button>
                ) : null}
              </div>
              <p className="text-sm leading-relaxed whitespace-pre-wrap">{turn.content}</p>

              {turn.steps && turn.steps.length > 0 ? (
                <div className="flex flex-wrap gap-1.5 pt-1">
                  {turn.steps.map((s, idx) => (
                    <span
                      key={idx}
                      className="inline-flex items-center gap-1 rounded border border-rule bg-surface px-2 py-0.5 font-mono text-[10.5px] text-graphite"
                      title={s.summary}
                    >
                      <span className="font-semibold text-forest">{s.category}</span>
                      <span>{s.tool}</span>
                    </span>
                  ))}
                </div>
              ) : null}

              {turn.approvalIds && turn.approvalIds.length > 0 ? (
                <div className="space-y-2 pt-1">
                  {turn.approvalIds.map((aid) => {
                    const apr = approvals.find((a) => a.id === aid);
                    if (!apr) return null;
                    return (
                      <div
                        key={aid}
                        className="rounded border border-ochre/30 bg-ochre-tint/40 p-2.5 flex flex-wrap items-center justify-between gap-2"
                      >
                        <div>
                          <div className="font-medium text-ink">{apr.title}</div>
                          <div className="text-[11px] text-graphite">{apr.description}</div>
                        </div>
                        {apr.status === "pending" ? (
                          <div className="flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => void decideApproval(apr.id, "approved")}
                              className="inline-flex items-center gap-1 rounded bg-forest px-2.5 py-1 text-[11px] font-medium text-white"
                            >
                              <Check className="h-3 w-3" /> Approve
                            </button>
                            <button
                              type="button"
                              onClick={() => void decideApproval(apr.id, "rejected")}
                              className="inline-flex items-center gap-1 rounded border border-rule bg-surface px-2.5 py-1 text-[11px] font-medium text-crimson"
                            >
                              <X className="h-3 w-3" /> Reject
                            </button>
                          </div>
                        ) : (
                          <span className="rounded bg-surface px-2 py-0.5 text-[11px] font-medium capitalize text-graphite">
                            {apr.status}
                          </span>
                        )}
                      </div>
                    );
                  })}
                </div>
              ) : null}
            </div>
          ))}
        </div>
      ) : null}

      {running ? (
        <div className="flex items-center justify-between rounded border border-forest/20 bg-forest-tint/50 px-3 py-2 text-xs text-forest">
          <span>Smiley is analysing your request and running authorized tools...</span>
          <button
            type="button"
            onClick={handleStopOperation}
            className="inline-flex items-center gap-1 rounded bg-crimson px-2.5 py-1 text-[11px] font-medium text-white"
          >
            <Square className="h-3 w-3" /> Stop
          </button>
        </div>
      ) : null}

      {voiceError || error ? (
        <div role="alert" className="text-xs text-crimson">
          {voiceError || error}
        </div>
      ) : null}

      <form onSubmit={handleSubmit} className="flex flex-col gap-2 sm:flex-row">
        <div className="relative flex-1 flex items-center gap-2">
          <input
            type="text"
            value={input}
            disabled={!isLiveBackend || !aiConfigured || running}
            onChange={(e) => setInput(e.target.value)}
            placeholder={
              !isLiveBackend
                ? "Start FastAPI backend to use Smiley Command Centre"
                : !aiConfigured
                  ? "Configure Gemini or Ollama in backend/.env to enable commands"
                  : isListening
                    ? "Listening... speak your command"
                    : 'Ask Smiley anything — e.g., "Summarise my urgent emails" or "Remind me at 8 AM to study Java"'
            }
            className="flex-1 rounded-md border border-rule bg-paper px-3.5 py-2 text-sm text-ink placeholder:text-ash focus:border-forest focus:bg-surface focus:outline-none disabled:opacity-60"
          />
          <button
            type="button"
            disabled={!sttSupported || !isLiveBackend || !aiConfigured || running}
            onClick={() => (isListening ? stopListening() : startListening())}
            aria-label={isListening ? "Stop voice recording" : "Start voice command"}
            title={
              sttSupported
                ? isListening
                  ? "Stop recording"
                  : "Speak command"
                : "Speech recognition unsupported in this browser"
            }
            className={[
              "rounded-md border p-2 transition-colors disabled:opacity-40",
              isListening
                ? "border-crimson bg-crimson-tint text-crimson"
                : "border-rule bg-paper text-graphite hover:text-ink",
            ].join(" ")}
          >
            {isListening ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
          </button>
        </div>
        <button
          type="submit"
          disabled={!isLiveBackend || !aiConfigured || !input.trim() || running}
          className="inline-flex items-center justify-center gap-1.5 rounded-md bg-forest px-4 py-2 text-xs font-medium text-white hover:bg-forest-soft disabled:opacity-50 transition-colors shrink-0"
        >
          <Send className="h-3.5 w-3.5" />
          <span>Run</span>
        </button>
      </form>
    </section>
  );
}

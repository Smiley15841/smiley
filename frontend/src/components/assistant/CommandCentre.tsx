import { useRef, useState, type FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  Check,
  Mic,
  MicOff,
  Send,
  Square,
  Terminal,
  Volume2,
  VolumeX,
  X,
} from "lucide-react";
import { useWorkspace } from "../../context/WorkspaceContext";
import { useVoiceAssistant } from "../../hooks/useVoiceAssistant";
import { sendAssistantCommandApi, type ApiToolStep } from "../../lib/api";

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
  const abortRef = useRef<AbortController | null>(null);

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
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-rule pb-3">
        <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-[0.1em] text-forest">
          <Terminal className="h-3.5 w-3.5" />
          <span>Command Centre (Text &amp; Voice)</span>
        </div>

        <div className="flex items-center gap-2">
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

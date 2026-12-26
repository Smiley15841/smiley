type OrbState = "idle" | "listening" | "thinking" | "executing" | "speaking" | "awaiting_approval";

const STATE_LABEL: Record<OrbState, string> = {
  idle: "Standby · Systems nominal",
  listening: "Listening · Voice capture active",
  thinking: "Planning · Analyzing objective",
  executing: "Executing · Coordinating tools",
  speaking: "Speaking · Voice output",
  awaiting_approval: "Awaiting authorization",
};

export function SmileyOrb({ state = "idle" }: { state?: OrbState }) {
  const ringColor =
    state === "awaiting_approval"
      ? "border-ochre shadow-[0_0_24px_rgba(230,194,122,0.28)]"
      : state === "listening"
        ? "border-crimson shadow-[0_0_24px_rgba(248,113,113,0.28)]"
        : state === "thinking" || state === "executing" || state === "speaking"
          ? "border-forest-soft shadow-[0_0_28px_rgba(34,211,238,0.35)]"
          : "border-forest/50 shadow-[0_0_16px_rgba(8,145,178,0.18)]";

  const pulse = state !== "idle" ? "animate-pulse" : "";

  return (
    <div className="flex items-center gap-3.5">
      <div
        aria-hidden="true"
        className={`relative flex h-11 w-11 shrink-0 items-center justify-center rounded-full border-2 bg-paper transition-all duration-300 ${ringColor}`}
      >
        <div className={`h-7 w-7 rounded-full border border-forest-soft/40 bg-forest/20 flex items-center justify-center ${pulse}`}>
          <div className="h-2.5 w-2.5 rounded-full bg-forest-soft" />
        </div>
      </div>
      <div className="min-w-0">
        <div className="font-mono text-[10.5px] uppercase tracking-[0.14em] text-forest-soft">
          Smiley Core OS
        </div>
        <div className="text-xs text-graphite truncate">{STATE_LABEL[state]}</div>
      </div>
    </div>
  );
}

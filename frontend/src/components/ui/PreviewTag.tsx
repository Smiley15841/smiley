export function PreviewTag({
  label = "Preview data",
  live = false,
}: {
  label?: string;
  live?: boolean;
}) {
  return (
    <span
      className={[
        "inline-flex items-center rounded border px-1.5 py-0.5 text-[10.5px] font-medium uppercase tracking-[0.06em]",
        live
          ? "border-forest/25 bg-forest-tint text-forest"
          : "border-rule bg-stone text-graphite",
      ].join(" ")}
      title={
        live
          ? "Connected to FastAPI & Supabase PostgreSQL"
          : "Prototype data shown while backend or integration is offline"
      }
    >
      {live ? "Live data" : label}
    </span>
  );
}

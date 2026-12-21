import type { ReactNode } from "react";

interface PageHeaderProps {
  title: string;
  subtitle?: string;
  meta?: string;
  actions?: ReactNode;
}

export function PageHeader({ title, subtitle, meta, actions }: PageHeaderProps) {
  return (
    <header className="flex flex-col gap-3 border-b border-rule pb-5 sm:flex-row sm:items-end sm:justify-between">
      <div>
        {meta ? (
          <div className="text-[11px] font-medium uppercase tracking-[0.12em] text-ash mb-1">
            {meta}
          </div>
        ) : null}
        <h1 className="font-editorial text-2xl sm:text-3xl font-normal text-ink leading-tight">
          {title}
        </h1>
        {subtitle ? <p className="mt-1 text-sm text-graphite">{subtitle}</p> : null}
      </div>
      {actions ? <div className="flex items-center gap-2 shrink-0">{actions}</div> : null}
    </header>
  );
}

import { type ReactNode } from "react";

import { cn } from "@/lib/cn";

export interface SectionCardProps {
  title?: ReactNode;
  eyebrow?: ReactNode;
  description?: ReactNode;
  action?: ReactNode;
  /** Padding interne. Default md. */
  padding?: "none" | "sm" | "md" | "lg";
  className?: string;
  bodyClassName?: string;
  /** Slot décoratif rendu en absolute top, ex: `<AccentLine tone="info" />`. */
  accent?: ReactNode;
  children: ReactNode;
  /** Rend la section en `aside`/`article` plutôt que `section`. */
  as?: "section" | "aside" | "article";
}

const paddingMap: Record<NonNullable<SectionCardProps["padding"]>, string> = {
  none: "p-0",
  sm: "p-4",
  md: "p-5",
  lg: "p-6",
};

export function SectionCard({
  title,
  eyebrow,
  description,
  action,
  padding = "md",
  className,
  bodyClassName,
  accent,
  children,
  as = "section",
}: SectionCardProps) {
  const Tag = as;
  const showHeader = Boolean(title || eyebrow || description || action);
  return (
    <Tag
      className={cn(
        "relative rounded-xl border border-line bg-bg-2",
        paddingMap[padding],
        className,
      )}
    >
      {accent}
      {showHeader && (
        <header
          className={cn(
            "flex flex-wrap items-start justify-between gap-3",
            padding === "none" ? "px-5 pt-5" : "mb-4",
          )}
        >
          <div className="min-w-0">
            {eyebrow && (
              <div className="mb-1 text-[10px] font-bold uppercase tracking-[0.18em] text-text-5">
                {eyebrow}
              </div>
            )}
            {title && (
              <h2 className="m-0 text-[14px] font-bold tracking-tight text-text">
                {title}
              </h2>
            )}
            {description && (
              <div className="mt-1 text-[11.5px] text-text-3">
                {description}
              </div>
            )}
          </div>
          {action}
        </header>
      )}
      <div className={cn(bodyClassName)}>{children}</div>
    </Tag>
  );
}

/** Filet d'accent à coller en haut d'une SectionCard. */
export function AccentLine({
  tone = "info",
  className,
}: {
  tone?: "info" | "success" | "danger" | "warning" | "accent" | "violet";
  className?: string;
}) {
  const map = {
    info: "bg-blue",
    success: "bg-emerald",
    danger: "bg-red",
    warning: "bg-amber",
    accent: "bg-cyan",
    violet: "bg-violet",
  } as const;
  return (
    <span
      aria-hidden
      className={cn(
        "pointer-events-none absolute inset-x-5 top-0 h-[2px] rounded-full",
        map[tone],
        className,
      )}
    />
  );
}

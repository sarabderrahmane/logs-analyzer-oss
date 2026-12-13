import { type ReactNode } from "react";
import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/lib/cn";

const kpiCardStyles = cva(
  [
    "relative overflow-hidden rounded-[10px] border border-line",
    "bg-bg-2",
  ],
  {
    variants: {
      size: {
        md: "p-4",
        lg: "p-5",
      },
    },
    defaultVariants: {
      size: "md",
    },
  },
);

const accentBar = cva(
  "absolute inset-x-0 top-0 h-[2px] opacity-90",
  {
    variants: {
      tone: {
        info: "bg-blue",
        success: "bg-emerald",
        accent: "bg-cyan",
        warning: "bg-amber",
        danger: "bg-red",
        violet: "bg-violet",
        muted: "bg-text-5",
      },
    },
    defaultVariants: { tone: "info" },
  },
);

// UI-pass : reduit la taille des valeurs KPI pour qu'elles ne dominent plus
// le H1 de la page (audit Agent A 2026-05-04). md: 30->24, lg: 40->30.
const valueStyles = cva(
  "mt-2 font-mono font-semibold leading-tight tracking-tight text-text tabular-nums",
  {
    variants: {
      size: {
        md: "text-[22px]",
        lg: "text-[30px]",
      },
    },
    defaultVariants: { size: "md" },
  },
);

const deltaStyles = cva(
  "inline-flex items-center font-mono text-[11px] font-semibold tabular-nums",
  {
    variants: {
      direction: {
        up: "text-emerald",
        down: "text-red",
        flat: "text-text-4",
      },
    },
    defaultVariants: { direction: "flat" },
  },
);

type Tone = NonNullable<VariantProps<typeof accentBar>["tone"]>;

export interface KpiCardProps {
  label: ReactNode;
  value: ReactNode;
  sublabel?: ReactNode;
  tone?: Tone;
  delta?: number;
  trailing?: ReactNode;
  size?: "md" | "lg";
  /**
   * UI-pass 2026-05-04 : l'accent bar (1px neon top) etait peinte sur
   * CHAQUE KpiCard, ce qui creait un effet jukebox sur l'Overview.
   * Desormais opt-in via ``withAccent`` — par defaut OFF.
   */
  withAccent?: boolean;
  className?: string;
}

export function KpiCard({
  label,
  value,
  sublabel,
  tone = "info",
  delta,
  trailing,
  size = "md",
  withAccent = false,
  className,
}: KpiCardProps) {
  return (
    <article className={cn(kpiCardStyles({ size }), className)}>
      {withAccent && <span aria-hidden className={accentBar({ tone })} />}
      <header className="flex items-start justify-between gap-2.5">
        <span className="text-[10px] font-semibold uppercase tracking-[0.16em] text-text-4">
          {label}
        </span>
        {trailing}
      </header>
      <div className={valueStyles({ size })}>{value}</div>
      <footer className="mt-1.5 flex flex-wrap items-center gap-2.5">
        {sublabel && (
          <span className="text-[11px] text-text-3">{sublabel}</span>
        )}
        {typeof delta === "number" && (
          <span
            className={deltaStyles({
              direction: delta > 0 ? "up" : delta < 0 ? "down" : "flat",
            })}
          >
            {delta > 0 ? "+" : ""}
            {delta}
          </span>
        )}
      </footer>
    </article>
  );
}

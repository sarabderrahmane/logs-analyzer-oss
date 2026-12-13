import { type ReactNode } from "react";
import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/lib/cn";

// UI-pass : badges 9.5px mono caps illisibles (audit Agent A 2026-05-04).
// Passage a 11px sans-semibold rounded-full sans border = lecture instantanee.
// Le mono+caps est desormais reserve aux IDs de session (cf SessionsListRow).
const statusStyles = cva(
  [
    "inline-flex items-center gap-1.5",
    "rounded-md",
    "px-2 py-[2px] text-[11px] font-semibold",
    "whitespace-nowrap",
  ],
  {
    variants: {
      tone: {
        success: "bg-emerald/12 text-emerald",
        info: "bg-blue/12 text-blue",
        accent: "bg-cyan/12 text-cyan",
        warning: "bg-amber/12 text-amber",
        danger: "bg-red/12 text-red",
        neutral: "bg-line/70 text-text-3",
        muted: "bg-transparent text-text-4",
      },
    },
    defaultVariants: {
      tone: "neutral",
    },
  },
);

export interface StatusBadgeProps
  extends VariantProps<typeof statusStyles> {
  children: ReactNode;
  /** Affiche un point coloré en préfixe (utile pour live status). */
  dot?: boolean;
  className?: string;
}

const dotByTone: Record<NonNullable<StatusBadgeProps["tone"]>, string> = {
  success: "bg-emerald",
  info: "bg-blue",
  accent: "bg-cyan",
  warning: "bg-amber",
  danger: "bg-red",
  neutral: "bg-text-4",
  muted: "bg-text-5",
};

export function StatusBadge({
  children,
  tone = "neutral",
  dot,
  className,
}: StatusBadgeProps) {
  return (
    <span className={cn(statusStyles({ tone }), className)}>
      {dot && (
        <span
          aria-hidden
          className={cn(
            "h-1.5 w-1.5 rounded-full",
            dotByTone[tone ?? "neutral"],
          )}
        />
      )}
      {children}
    </span>
  );
}

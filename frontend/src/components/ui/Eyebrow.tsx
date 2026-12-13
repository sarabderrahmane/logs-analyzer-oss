import { type ReactNode } from "react";
import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/lib/cn";

const eyebrowStyles = cva(
  "inline-flex items-center gap-2.5 font-bold uppercase",
  {
    variants: {
      tone: {
        info: "text-blue",
        accent: "text-cyan",
        muted: "text-text-4",
        violet: "text-violet",
        warning: "text-amber",
      },
      size: {
        sm: "text-[10px] tracking-[0.16em]",
        md: "text-[11px] tracking-[0.18em]",
      },
    },
    defaultVariants: {
      tone: "muted",
      size: "sm",
    },
  },
);

export interface EyebrowProps
  extends VariantProps<typeof eyebrowStyles> {
  children: ReactNode;
  className?: string;
  withDot?: boolean;
}

const dotMap = {
  info: "bg-blue",
  accent: "bg-cyan",
  muted: "bg-text-4",
  violet: "bg-violet",
  warning: "bg-amber",
} as const;

export function Eyebrow({
  children,
  tone = "muted",
  size = "sm",
  className,
  withDot,
}: EyebrowProps) {
  return (
    <span className={cn(eyebrowStyles({ tone, size }), className)}>
      {withDot && (
        <span
          aria-hidden
          className={cn(
            "inline-block h-1.5 w-1.5 rounded-full",
            "live-dot motion-reduce:animate-none",
            dotMap[tone ?? "muted"],
          )}
        />
      )}
      {children}
    </span>
  );
}

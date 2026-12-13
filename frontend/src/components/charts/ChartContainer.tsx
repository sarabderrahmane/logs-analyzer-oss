"use client";

/**
 * T-F-35 — Wrapper responsive pour les charts Visx.
 *
 * Utilise `ParentSize` de @visx/responsive pour mesurer le container parent
 * via ResizeObserver, et passe `width`/`height` aux enfants via render-prop.
 *
 * Convention : tous les charts métier prennent `width: number; height: number`
 * en props et ne se soucient pas du ResizeObserver. Ce composant les place
 * dans un container Tailwind cohérent.
 */
import { ParentSize } from "@visx/responsive";
import type { ReactNode } from "react";

import { cn } from "@/lib/cn";

interface ChartContainerProps {
  /** ratio width/height (default = adaptive). Si fourni, height = width / ratio. */
  ratio?: number;
  /** hauteur fixe en px si pas de ratio. */
  height?: number;
  /** classe Tailwind appliquée au wrapper. */
  className?: string;
  /** label a11y (role="img" + aria-label). */
  ariaLabel?: string;
  /** description accessible additionnelle. */
  ariaDescribedBy?: string;
  /** render-prop : reçoit width/height calculés. */
  children: (size: { width: number; height: number }) => ReactNode;
}

export function ChartContainer({
  ratio,
  height,
  className,
  ariaLabel,
  ariaDescribedBy,
  children,
}: ChartContainerProps) {
  return (
    <div
      role="img"
      aria-label={ariaLabel}
      aria-describedby={ariaDescribedBy}
      className={cn("relative w-full", className)}
      style={height && !ratio ? { height } : undefined}
    >
      <ParentSize debounceTime={20}>
        {({ width: w }) => {
          if (!w) return null;
          const h = ratio ? Math.max(120, w / ratio) : (height ?? 240);
          return children({ width: w, height: h });
        }}
      </ParentSize>
    </div>
  );
}

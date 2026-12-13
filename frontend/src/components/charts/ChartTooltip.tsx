"use client";

/**
 * T-F-35 — Tooltip Visx stylé cohérent avec le design system.
 *
 * Wrapper léger autour de @visx/tooltip qui respecte la palette du dashboard.
 * Pour les cas simples, exposer un composant statique. Pour les cas qui
 * nécessitent useTooltip(), réutiliser directement les hooks @visx/tooltip
 * dans le chart parent.
 */
import { defaultStyles, TooltipWithBounds } from "@visx/tooltip";
import type { ReactNode } from "react";

import { cn } from "@/lib/cn";

const baseStyles = {
  ...defaultStyles,
  background: "#FFFFFF",
  border: "1px solid #D8DFE9",
  borderRadius: 7,
  padding: "8px 12px",
  color: "#101828",
  fontSize: 12,
  boxShadow: "0 8px 24px rgba(16,24,40,0.12)",
  pointerEvents: "none" as const,
};

interface ChartTooltipProps {
  top?: number;
  left?: number;
  className?: string;
  children: ReactNode;
}

export function ChartTooltip({
  top,
  left,
  className,
  children,
}: ChartTooltipProps) {
  return (
    <TooltipWithBounds top={top} left={left} style={baseStyles}>
      <div className={cn("font-mono text-[12px] leading-relaxed", className)}>
        {children}
      </div>
    </TooltipWithBounds>
  );
}

/** Ligne du tooltip avec un pastille de couleur + label + value. */
export function TooltipRow({
  color,
  label,
  value,
}: {
  color?: string;
  label: string;
  value: ReactNode;
}) {
  return (
    <div className="flex items-center gap-2">
      {color && (
        <span
          aria-hidden
          className="block h-2 w-2 rounded-sm"
          style={{ background: color }}
        />
      )}
      <span className="text-text-3">{label}</span>
      <span className="ml-auto font-bold text-text">{value}</span>
    </div>
  );
}

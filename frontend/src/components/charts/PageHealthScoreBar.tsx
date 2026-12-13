"use client";

/**
 * F5-09 — Bar visualisant un score 0-100 avec couleur contextuelle :
 * rouge < 40, orange 40-69, vert ≥ 70.
 *
 * Composant minimal réutilisable dans une cellule DataTable ou une carte.
 */

import { cn } from "@/lib/cn";

export interface PageHealthScoreBarProps {
  score: number;
  /** Affiche les chip badges des reasons à droite. */
  reasons?: string[];
  width?: number | string;
  height?: number;
  className?: string;
}

function colorFor(score: number): string {
  if (score < 40) return "#EF4444";
  if (score < 70) return "#F59E0B";
  return "#10B981";
}

export function PageHealthScoreBar({
  score,
  reasons,
  width = 100,
  height = 18,
  className,
}: PageHealthScoreBarProps) {
  const pct = Math.max(0, Math.min(100, score));
  const color = colorFor(score);
  return (
    <div
      className={cn("flex items-center gap-2", className)}
      role="img"
      aria-label={`Health score ${score} / 100${reasons && reasons.length ? `, raisons : ${reasons.join(", ")}` : ""}`}
    >
      <div
        className="relative overflow-hidden rounded-sm bg-bg-3"
        style={{ width, height }}
      >
        <div
          aria-hidden
          className="h-full transition-[width] duration-500"
          style={{
            width: `${pct}%`,
            background: color,
            boxShadow: `inset 0 0 0 1px ${color}`,
          }}
        />
        <span
          className="absolute inset-0 flex items-center justify-center font-mono text-[10px] font-bold text-white drop-shadow"
          aria-hidden
        >
          {Math.round(score)}
        </span>
      </div>
      {reasons && reasons.length > 0 && (
        <ul
          aria-hidden
          className="flex flex-wrap gap-0.5 text-[9px] uppercase tracking-wider"
        >
          {reasons.slice(0, 3).map((r) => (
            <li
              key={r}
              className="rounded-sm bg-line/40 px-1 py-px text-text-3"
            >
              {r}
            </li>
          ))}
          {reasons.length > 3 && (
            <li className="text-text-4">+{reasons.length - 3}</li>
          )}
        </ul>
      )}
    </div>
  );
}

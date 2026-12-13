"use client";

/**
 * T-F-49 — Timeline overlaid 2 séries (A et B), même axe X.
 *
 * Réutilise StackedAreaTimeline avec deux séries : visuellement les aires
 * se superposent → vue immédiate des écarts.
 */
import { StackedAreaTimeline } from "@/components/charts/StackedAreaTimeline";
import type { TimelineDay } from "@/hooks/queries/useCompare";

interface Props {
  a: TimelineDay[];
  b: TimelineDay[];
  width?: number;
  height?: number;
}

export function OverlaidTimeline({
  a,
  b,
  width = 900,
  height = 320,
}: Props) {
  if (a.length === 0 && b.length === 0) {
    return (
      <p className="text-[12px] text-text-3">Pas de timeline disponible.</p>
    );
  }
  // Build union of all days, fill missing with 0.
  const dayMap = new Map<string, { A: number; B: number }>();
  for (const p of a) {
    const cur = dayMap.get(p.day) ?? { A: 0, B: 0 };
    cur.A = p.hits;
    dayMap.set(p.day, cur);
  }
  for (const p of b) {
    const cur = dayMap.get(p.day) ?? { A: 0, B: 0 };
    cur.B = p.hits;
    dayMap.set(p.day, cur);
  }
  const days = Array.from(dayMap.keys()).sort();
  const points = days.map((day) => {
    const v = dayMap.get(day)!;
    return { day, values: { A: v.A, B: v.B } };
  });
  return (
    <StackedAreaTimeline
      width={width}
      height={height}
      points={points}
      series={[
        { key: "A", label: "Session A" },
        { key: "B", label: "Session B" },
      ]}
    />
  );
}

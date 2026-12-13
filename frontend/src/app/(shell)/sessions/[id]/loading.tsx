/** T-F-08 — Skeleton pour le détail d'une session (KPIs + cards). */

import { Skeleton } from "@/components/ui";

export default function Loading() {
  return (
    <div
      className="content fade-up"
      role="status"
      aria-busy="true"
      aria-label="Chargement de la session"
    >
      <div className="mx-auto grid max-w-[1400px] gap-6">
        {/* Header skeleton */}
        <div>
          <Skeleton className="mb-3 h-3.5 w-[120px]" />
          <Skeleton className="h-10 w-[360px]" />
        </div>

        {/* KPI cards row */}
        <div className="grid grid-cols-[repeat(auto-fit,minmax(220px,1fr))] gap-3">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-[110px]" />
          ))}
        </div>

        {/* Wide card rows */}
        {Array.from({ length: 3 }).map((_, i) => (
          <Skeleton key={i} className="h-[280px]" />
        ))}
      </div>
    </div>
  );
}

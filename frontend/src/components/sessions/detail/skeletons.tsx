/**
 * T-F-23 — Skeletons par section pour la page détail session.
 *
 * Chaque skeleton imite la layout réelle de sa section pour réduire le
 * CLS (Cumulative Layout Shift). Les sections sont enveloppées par
 * `<Suspense fallback={<XxxSkeleton />}>` dans `[id]/page.tsx`.
 */

import { Skeleton } from "@/components/ui";

export function KpiHeroSkeleton() {
  return (
    <div className="grid grid-cols-1 gap-5 md:grid-cols-[minmax(260px,320px)_1fr]">
      <Skeleton className="h-[260px] rounded-xl" />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 lg:grid-rows-2">
        {Array.from({ length: 6 }).map((_, i) => (
          <Skeleton key={i} className="h-[110px]" />
        ))}
      </div>
    </div>
  );
}

export function BotsAndWasteSkeleton() {
  return (
    <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
      <Skeleton className="h-[260px] rounded-xl" />
      <Skeleton className="h-[260px] rounded-xl" />
    </div>
  );
}

export function TimelineFrequencySkeleton() {
  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-[1.4fr_1fr]">
      <Skeleton className="h-[260px] rounded-xl" />
      <Skeleton className="h-[260px] rounded-xl" />
    </div>
  );
}

export function TopUrlsSkeleton() {
  return <Skeleton className="h-[420px] rounded-xl" />;
}

export function StatusCodesSkeleton() {
  return <Skeleton className="h-[180px] rounded-xl" />;
}

export function MetaSkeleton() {
  return <Skeleton className="h-[120px] rounded-xl" />;
}

/**
 * T-F-08 — Loading skeleton pour la liste des sessions.
 * Affiché par Next.js App Router pendant le SSR de la page.
 */

import { Skeleton } from "@/components/ui";

export default function Loading() {
  return (
    <div
      className="content fade-up"
      role="status"
      aria-live="polite"
      aria-busy="true"
      aria-label="Chargement des sessions"
    >
      <div className="mx-auto max-w-[1200px]">
        <Skeleton className="mb-6 h-8 w-[220px]" />
        <div className="grid gap-3">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-[88px]" />
          ))}
        </div>
      </div>
    </div>
  );
}

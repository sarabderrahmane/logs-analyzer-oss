/** T-F-08 — Skeleton pour /upload (le form lui-même est client-only,
 * ce skeleton sert uniquement au tout 1er paint avant hydration). */

import { Skeleton } from "@/components/ui";

export default function Loading() {
  return (
    <div
      className="content fade-up"
      role="status"
      aria-busy="true"
      aria-label="Préparation du formulaire d'upload"
    >
      <div className="mx-auto grid max-w-[720px] gap-7">
        <Skeleton className="h-14 w-[320px]" />
        <Skeleton className="h-[380px] rounded-xl" />
      </div>
    </div>
  );
}

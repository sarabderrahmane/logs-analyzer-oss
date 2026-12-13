"use client";

/**
 * Phase 6.1 (Data Explorer) — charger un segment nommé DANS le builder.
 *
 * Symétrique de SaveSegmentButton : liste les segments applicables à la
 * session (`useSegments`, portée session ∪ projet ∪ globale) et, au clic,
 * matérialise le périmètre du segment en `QueryState` éditable via
 * `paramsToQueryState`. Contrairement au picker (`?segment_id=`, référence
 * vivante), ici on COPIE le périmètre dans l'établi pour le retravailler.
 */

import { Button } from "@/components/ui";
import {
  useSegments,
  type NamedSegment,
  type SegmentScope,
} from "@/hooks/queries/useSegments";
import { paramsToQueryState, type QueryState } from "@/lib/queryBuilder/types";
import { segmentParamSummary } from "@/lib/segments";

export interface LoadSegmentMenuProps {
  sessionId: string;
  onApply: (state: QueryState) => void;
}

const SCOPE_LABEL: Record<SegmentScope, string> = {
  session: "session",
  project: "projet",
  global: "global",
};

export function LoadSegmentMenu({ sessionId, onApply }: LoadSegmentMenuProps) {
  const { data: segments, isLoading } = useSegments(sessionId);

  const handleLoad = (segment: NamedSegment) => {
    onApply(paramsToQueryState(segment.params));
  };

  return (
    <details className="group relative">
      <summary
        className="inline-flex h-7 cursor-pointer select-none items-center gap-1 rounded-md border border-line bg-bg-2 px-2 text-[11px] font-medium text-text-3 hover:text-text-2 [&::-webkit-details-marker]:hidden"
        aria-label="Charger un segment"
      >
        Charger un segment
        <span aria-hidden>{"▾"}</span>
      </summary>
      <div
        role="menu"
        aria-label="Charger un segment"
        className="absolute left-0 z-10 mt-1 flex min-w-[280px] flex-col gap-1 rounded-md border border-line bg-bg-2 p-2 shadow-lg"
      >
        {isLoading && (
          <p className="px-2 py-1 text-[11px] text-text-5">Chargement…</p>
        )}
        {!isLoading && (!segments || segments.length === 0) && (
          <p className="px-2 py-1 text-[11px] text-text-5">
            Aucun segment nommé.
          </p>
        )}
        {segments?.map((seg) => {
          const summary = segmentParamSummary(seg.params);
          return (
            <Button
              key={seg.id}
              type="button"
              size="sm"
              variant="subtle"
              role="menuitem"
              onClick={() => handleLoad(seg)}
              className="flex flex-col items-start text-left"
              aria-label={`Charger le segment ${seg.name}`}
            >
              <span className="text-[12px] font-medium text-text">
                {seg.name}
              </span>
              <span className="text-[10px] text-text-5">
                {[SCOPE_LABEL[seg.scope], summary].filter(Boolean).join(" · ")}
              </span>
            </Button>
          );
        })}
      </div>
    </details>
  );
}

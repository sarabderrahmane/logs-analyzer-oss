"use client";

/**
 * T-F-26 — Orchestrateur côté client de la page /sessions/[id]/explore.
 *
 * Tient l'état QueryBuilder local (en mémoire + sync URL via T-F-33),
 * branche les hooks `useTopUrls` (résultats) + `useExploreAggregations`
 * (panel droit/bas) sur ce state.
 */

import { useEffect, useState } from "react";

import { ExploreLayout } from "./ExploreLayout";
import { QueryBuilder } from "./QueryBuilder";
import { ResultsTable } from "./ResultsTable";
import { AggregationsPanel } from "./AggregationsPanel";
import { PresetMenu } from "./PresetMenu";
import { SavedViewsMenu } from "./SavedViewsMenu";
import { LoadSegmentMenu } from "./LoadSegmentMenu";
import { SaveSegmentButton } from "./SaveSegmentButton";
import { ShareViewButton } from "./ShareViewButton";
import { ExportButton } from "@/components/ui/ExportButton";
import {
  emptyQueryState,
  queryStateToParams,
  type QueryState,
} from "@/lib/queryBuilder/types";
import { decodeShareIdFromHash, decodeStateFromHash } from "@/lib/urlState";

export interface ExploreClientProps {
  sessionId: string;
}

export function ExploreClient({ sessionId }: ExploreClientProps) {
  // Initial state: hydrate from URL hash if available (T-F-33), else empty.
  // Le hash court `#s=<id>` (phase 5.7) se résout côté serveur dans le
  // useEffect ci-dessous ; le hash legacy `#q=<lz>` se décode localement.
  const [state, setState] = useState<QueryState>(() => {
    if (typeof window === "undefined") return emptyQueryState();
    return decodeStateFromHash(window.location.hash) ?? emptyQueryState();
  });

  useEffect(() => {
    if (typeof window === "undefined") return;
    const shareId = decodeShareIdFromHash(window.location.hash);
    if (!shareId) return;
    const controller = new AbortController();
    fetch(`/api/v1/sessions/${sessionId}/shared-views/${shareId}`, {
      signal: controller.signal,
      cache: "no-store",
    })
      .then((res) => (res.ok ? res.json() : null))
      .then((body: { state?: QueryState } | null) => {
        if (body?.state && typeof body.state === "object" && "groups" in body.state) {
          setState(body.state);
        }
      })
      .catch(() => {
        // Lien expiré / supprimé / offline : on reste sur l'état vide.
      });
    return () => controller.abort();
  }, [sessionId]);

  const params = queryStateToParams(state);

  return (
    <ExploreLayout
      autoSaveId="explore-workbench"
      filters={
        <div className="flex flex-col gap-4">
          <PresetMenu onApply={(next: QueryState) => setState(next)} />
          <div className="flex flex-wrap items-center gap-2">
            <SavedViewsMenu
              sessionId={sessionId}
              currentState={state}
              onApply={(next: QueryState) => setState(next)}
            />
            <LoadSegmentMenu
              sessionId={sessionId}
              onApply={(next: QueryState) => setState(next)}
            />
          </div>
          <QueryBuilder value={state} onChange={setState} />
          <div className="flex items-center justify-end">
            <SaveSegmentButton sessionId={sessionId} state={state} />
          </div>
        </div>
      }
      results={
        <div className="flex h-full flex-col gap-3">
          <div className="flex items-center justify-end gap-2">
            <ShareViewButton sessionId={sessionId} state={state} />
            <ExportButton sessionId={sessionId} params={params} />
          </div>
          <ResultsTable sessionId={sessionId} params={params} />
        </div>
      }
      aggregations={<AggregationsPanel sessionId={sessionId} params={params} />}
    />
  );
}

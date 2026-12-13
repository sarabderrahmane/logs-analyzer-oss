"use client";

/**
 * EXT-C — Hook ratio Pages Actives SEO vs Inactives.
 *
 * "Pages actives" = ont reçu au moins 1 visite organique (referer Google /
 * Bing / DuckDuckGo) sur la fenêtre logs.
 * "Pages inactives" = vues uniquement par les bots, jamais par un humain
 * issu d'un moteur de recherche.
 *
 * Backend Phase 3 endpoint /active-pages?status=active|inactive (count).
 * Si non livré, on retombe sur { unavailable: true }.
 */
import { useQuery } from "@tanstack/react-query";

import { queryKeys } from "@/lib/queryKeys";
import {
  segmentParamsToSearchParams,
  type SegmentBackendParams,
} from "@/lib/segments";

export interface ActivePagesRatio {
  active: number;
  inactive: number;
  total: number;
  active_pct: number;
  unavailable?: true;
}

const KEY = "active-pages-ratio" as const;

async function fetchCount(
  sessionId: string,
  status: "active" | "inactive",
  segmentParams: SegmentBackendParams,
  signal?: AbortSignal,
): Promise<number | null> {
  try {
    const qs = segmentParamsToSearchParams(segmentParams);
    qs.set("status", status);
    qs.set("count_only", "true");
    const res = await fetch(
      `/api/v1/sessions/${encodeURIComponent(
        sessionId,
      )}/active-pages?${qs.toString()}`,
      { signal, cache: "no-store" },
    );
    if (!res.ok) return null;
    const data = (await res.json()) as { count?: number; total?: number };
    return data.count ?? data.total ?? 0;
  } catch {
    return null;
  }
}

export function useActivePagesRatio(
  sessionId: string,
  opts: { enabled?: boolean; segmentParams?: SegmentBackendParams } = {},
) {
  const segmentParams = opts.segmentParams ?? {};
  return useQuery<ActivePagesRatio>({
    queryKey: [...queryKeys.sessions.detail(sessionId), KEY, segmentParams],
    queryFn: async ({ signal }) => {
      const [active, inactive] = await Promise.all([
        fetchCount(sessionId, "active", segmentParams, signal),
        fetchCount(sessionId, "inactive", segmentParams, signal),
      ]);
      if (active === null || inactive === null) {
        return { active: 0, inactive: 0, total: 0, active_pct: 0, unavailable: true };
      }
      const total = active + inactive;
      const pct = total > 0 ? (active / total) * 100 : 0;
      return { active, inactive, total, active_pct: pct };
    },
    enabled: opts.enabled ?? Boolean(sessionId),
    staleTime: 60_000,
    retry: false,
  });
}

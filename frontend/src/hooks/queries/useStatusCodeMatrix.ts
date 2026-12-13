"use client";

/**
 * F5-07 — Hook matrice (jour × code HTTP).
 *
 * Endpoint cible :
 *   GET /api/v1/sessions/{id}/status-code-matrix?bot_family=googlebot
 *   → { days: [...], codes: [...], cells: [{day, code, count}] }
 */
import { useQuery } from "@tanstack/react-query";

import { queryKeys } from "@/lib/queryKeys";
import {
  segmentParamsToSearchParams,
  type SegmentBackendParams,
} from "@/lib/segments";

export interface StatusCodeMatrixData {
  days: string[];
  codes: string[];
  cells: { day: string; code: string; count: number }[];
  unavailable?: boolean;
}

const KEY = "status-code-matrix" as const;

const FALLBACK: StatusCodeMatrixData = {
  days: [],
  codes: [],
  cells: [],
  unavailable: true,
};

export function useStatusCodeMatrix(
  sessionId: string,
  opts: { botFamily?: string; segmentParams?: SegmentBackendParams } = {},
) {
  const botFamily = opts.botFamily ?? "googlebot";
  const segmentParams = opts.segmentParams ?? {};

  return useQuery<StatusCodeMatrixData>({
    queryKey: [
      ...queryKeys.sessions.detail(sessionId),
      KEY,
      botFamily,
      segmentParams,
    ],
    queryFn: async () => {
      try {
        const qs = segmentParamsToSearchParams(segmentParams);
        qs.set("bot_family", botFamily);
        const url = `/api/v1/sessions/${encodeURIComponent(
          sessionId,
        )}/status-code-matrix?${qs.toString()}`;
        const res = await fetch(url, { cache: "no-store" });
        if (!res.ok) return FALLBACK;
        const json = (await res.json()) as Partial<StatusCodeMatrixData>;
        return {
          days: json.days ?? [],
          codes: json.codes ?? [],
          cells: json.cells ?? [],
        };
      } catch {
        return FALLBACK;
      }
    },
    staleTime: 60_000,
    enabled: Boolean(sessionId),
  });
}

"use client";

/**
 * F5-04 — Hook histogramme distribution de l'âge du dernier crawl Googlebot.
 *
 * Endpoint cible (Phase 5 backend) :
 *   GET /api/v1/sessions/{id}/days-since-crawl-histogram
 *   → { buckets: [{ label, count, danger }], total: int }
 */
import { useQuery } from "@tanstack/react-query";

import { queryKeys } from "@/lib/queryKeys";
import {
  segmentParamsToSearchParams,
  type SegmentBackendParams,
} from "@/lib/segments";

export interface DaysSinceCrawlBucket {
  label: string;
  count: number;
  danger: boolean;
}

export interface DaysSinceCrawlData {
  buckets: DaysSinceCrawlBucket[];
  total: number;
  unavailable?: boolean;
}

const KEY = "days-since-crawl-histogram" as const;

const FALLBACK: DaysSinceCrawlData = {
  buckets: [
    { label: "Aujourd'hui", count: 0, danger: false },
    { label: "1-7 jours", count: 0, danger: false },
    { label: "8-30 jours", count: 0, danger: false },
    { label: "31-60 jours", count: 0, danger: false },
    { label: "61-130 jours", count: 0, danger: false },
    { label: ">130 jours", count: 0, danger: true },
  ],
  total: 0,
  unavailable: true,
};

export function useDaysSinceCrawlHistogram(
  sessionId: string,
  segmentParams: SegmentBackendParams = {},
) {
  return useQuery<DaysSinceCrawlData>({
    queryKey: [...queryKeys.sessions.detail(sessionId), KEY, segmentParams],
    queryFn: async () => {
      try {
        const qs = segmentParamsToSearchParams(segmentParams);
        if (!qs.has("bot_family")) qs.set("bot_family", "googlebot");
        const suffix = qs.toString() ? `?${qs.toString()}` : "";
        const res = await fetch(
          `/api/v1/sessions/${encodeURIComponent(
            sessionId,
          )}/days-since-crawl-histogram${suffix}`,
          { cache: "no-store" },
        );
        if (!res.ok) return FALLBACK;
        const json = (await res.json()) as Partial<DaysSinceCrawlData>;
        return {
          buckets: json.buckets ?? FALLBACK.buckets,
          total: json.total ?? 0,
        };
      } catch {
        return FALLBACK;
      }
    },
    staleTime: 60_000,
    enabled: Boolean(sessionId),
  });
}

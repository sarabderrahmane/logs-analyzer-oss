"use client";

import { useQuery } from "@tanstack/react-query";

import { queryKeys } from "@/lib/queryKeys";
import {
  segmentParamsToSearchParams,
  type SegmentBackendParams,
} from "@/lib/segments";

export interface CrawlRatioRow {
  template: string;
  total_urls_known: number;
  urls_crawled: number;
  ratio_crawled: number;
  hits_googlebot: number;
}

export interface CrawlRatioByTemplateData {
  templates: CrawlRatioRow[];
  unavailable?: boolean;
}

const KEY = "crawl-ratio-by-template" as const;

const FALLBACK: CrawlRatioByTemplateData = {
  templates: [],
  unavailable: true,
};

export function useCrawlRatioByTemplate(
  sessionId: string,
  segmentParams: SegmentBackendParams = {},
) {
  return useQuery<CrawlRatioByTemplateData>({
    queryKey: [...queryKeys.sessions.detail(sessionId), KEY, segmentParams],
    queryFn: async () => {
      try {
        const qs = segmentParamsToSearchParams(segmentParams);
        if (!qs.has("bot_family")) qs.set("bot_family", "googlebot");
        const suffix = qs.toString() ? `?${qs.toString()}` : "";
        const res = await fetch(
          `/api/v1/sessions/${encodeURIComponent(
            sessionId,
          )}/crawl-ratio-by-template${suffix}`,
          { cache: "no-store" },
        );
        if (!res.ok) return FALLBACK;
        const json = (await res.json()) as Partial<
          CrawlRatioByTemplateData & { rows: CrawlRatioRow[] }
        >;
        return { templates: json.templates ?? json.rows ?? [] };
      } catch {
        return FALLBACK;
      }
    },
    staleTime: 60_000,
    enabled: Boolean(sessionId),
  });
}

"use client";

import { useQuery } from "@tanstack/react-query";

import { queryKeys } from "@/lib/queryKeys";
import {
  segmentParamsToSearchParams,
  type SegmentBackendParams,
} from "@/lib/segments";

export interface FunnelStage {
  name: string;
  count: number;
  dropoff_pct_from_previous: number | null;
}

export interface DiscoveryFunnelData {
  stages: FunnelStage[];
  sitemap_present?: boolean;
  enrich_done?: boolean;
  unavailable?: boolean;
}

const KEY = "discovery-funnel" as const;

const FALLBACK: DiscoveryFunnelData = { stages: [], unavailable: true };

const STAGE_LABELS: Record<string, string> = {
  in_sitemap: "Dans sitemap",
  crawled_by_googlebot: "Crawlées Googlebot",
  indexable: "Indexables",
  responded_2xx: "200 OK",
  active_seo: "Actives (referer SEO)",
  // Variants for ActiveInactiveFunnel
  crawled: "Crawlées Googlebot",
  with_2xx: "200 OK",
  with_seo_referer: "Actives SEO",
};

export function stageLabel(name: string): string {
  return STAGE_LABELS[name] ?? name.replace(/_/g, " ");
}

export function useDiscoveryFunnel(
  sessionId: string,
  segmentParams: SegmentBackendParams = {},
) {
  return useQuery<DiscoveryFunnelData>({
    queryKey: [...queryKeys.sessions.detail(sessionId), KEY, segmentParams],
    queryFn: async () => {
      try {
        const qs = segmentParamsToSearchParams(segmentParams);
        if (!qs.has("bot_family")) qs.set("bot_family", "googlebot");
        const suffix = qs.toString() ? `?${qs.toString()}` : "";
        const res = await fetch(
          `/api/v1/sessions/${encodeURIComponent(
            sessionId,
          )}/discovery-funnel${suffix}`,
          { cache: "no-store" },
        );
        if (!res.ok) return FALLBACK;
        const json = (await res.json()) as Partial<DiscoveryFunnelData>;
        return {
          stages: json.stages ?? [],
          sitemap_present: json.sitemap_present,
          enrich_done: json.enrich_done,
        };
      } catch {
        return FALLBACK;
      }
    },
    staleTime: 60_000,
    enabled: Boolean(sessionId),
  });
}

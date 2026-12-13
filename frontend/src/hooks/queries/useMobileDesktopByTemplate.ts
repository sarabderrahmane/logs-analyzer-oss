"use client";

/**
 * F5-05 — Hook split mobile vs desktop par template.
 */
import { useQuery } from "@tanstack/react-query";

import { queryKeys } from "@/lib/queryKeys";
import {
  segmentParamsToSearchParams,
  type SegmentBackendParams,
} from "@/lib/segments";

export interface MobileDesktopByTemplateRow {
  template: string;
  mobile_hits: number;
  desktop_hits: number;
  total: number;
  mobile_pct: number;
  desktop_pct: number;
  warning: boolean;
}

export interface MobileDesktopByTemplateData {
  templates: MobileDesktopByTemplateRow[];
  unavailable?: boolean;
}

const KEY = "mobile-desktop-by-template" as const;

const FALLBACK: MobileDesktopByTemplateData = {
  templates: [],
  unavailable: true,
};

export function useMobileDesktopByTemplate(
  sessionId: string,
  segmentParams: SegmentBackendParams = {},
) {
  return useQuery<MobileDesktopByTemplateData>({
    queryKey: [...queryKeys.sessions.detail(sessionId), KEY, segmentParams],
    queryFn: async () => {
      try {
        const qs = segmentParamsToSearchParams(segmentParams);
        if (!qs.has("bot_family")) qs.set("bot_family", "googlebot");
        const suffix = qs.toString() ? `?${qs.toString()}` : "";
        const res = await fetch(
          `/api/v1/sessions/${encodeURIComponent(
            sessionId,
          )}/mobile-desktop-by-template${suffix}`,
          { cache: "no-store" },
        );
        if (!res.ok) return FALLBACK;
        const json = (await res.json()) as Partial<MobileDesktopByTemplateData>;
        return { templates: json.templates ?? [] };
      } catch {
        return FALLBACK;
      }
    },
    staleTime: 60_000,
    enabled: Boolean(sessionId),
  });
}

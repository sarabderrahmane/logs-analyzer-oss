"use client";

import { useQuery } from "@tanstack/react-query";

import { queryKeys } from "@/lib/queryKeys";

export interface SegmentStatusBuckets {
  http_2xx: number;
  http_3xx: number;
  http_4xx: number;
  http_5xx: number;
  other: number;
}

export interface SegmentTemplateRow {
  template: string;
  hits: number;
  urls: number;
  avg_ttfb_ms?: number | null;
}

export interface SegmentSummary {
  total_hits: number;
  unique_urls: number;
  unique_ips: number;
  googlebot_hits: number;
  avg_response_ms?: number | null;
  p50_response_ms?: number | null;
  p95_response_ms?: number | null;
  window_start?: string | null;
  window_end?: string | null;
  status: SegmentStatusBuckets;
  top_templates: SegmentTemplateRow[];
}

export function useSegmentSummary(
  sessionId: string,
  params: Record<string, unknown> = {},
  opts: { enabled?: boolean } = {},
) {
  const cleaned = stripEmpty(params);
  return useQuery<SegmentSummary>({
    queryKey: [...queryKeys.sessions.detail(sessionId), "segment-summary", cleaned],
    queryFn: async () => {
      const qs = new URLSearchParams();
      for (const [key, value] of Object.entries(cleaned)) {
        qs.set(key, String(value));
      }
      const suffix = qs.toString() ? `?${qs.toString()}` : "";
      const res = await fetch(
        `/api/v1/sessions/${encodeURIComponent(sessionId)}/segment-summary${suffix}`,
      );
      if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
      return (await res.json()) as SegmentSummary;
    },
    enabled: opts.enabled ?? Boolean(sessionId),
    staleTime: 30_000,
  });
}

function stripEmpty(obj: Record<string, unknown>): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(obj)) {
    if (value !== undefined && value !== null && value !== "") out[key] = value;
  }
  return out;
}

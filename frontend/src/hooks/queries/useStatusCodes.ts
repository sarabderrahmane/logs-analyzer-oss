"use client";

import { useQuery } from "@tanstack/react-query";

import type { paths } from "@/lib/api-client";
import { queryKeys } from "@/lib/queryKeys";
import {
  segmentParamsToSearchParams,
  type SegmentBackendParams,
} from "@/lib/segments";

type Data =
  paths["/api/v1/sessions/{session_id}/status-codes"]["get"]["responses"]["200"]["content"]["application/json"];

export function useStatusCodes(
  id: string,
  params: SegmentBackendParams = {},
  opts: { enabled?: boolean } = {},
) {
  return useQuery<Data>({
    queryKey: [...queryKeys.sessions.detail(id), "status-codes", params] as const,
    queryFn: async () => {
      const qs = segmentParamsToSearchParams(params);
      const suffix = qs.toString() ? `?${qs.toString()}` : "";
      const res = await fetch(
        `/api/v1/sessions/${encodeURIComponent(id)}/status-codes${suffix}`,
      );
      if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
      return (await res.json()) as Data;
    },
    enabled: opts.enabled ?? Boolean(id),
    staleTime: 60_000,
  });
}

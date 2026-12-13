"use client";

import { useQuery } from "@tanstack/react-query";

import { apiClient, unwrap } from "@/lib/api-client";
import type { paths } from "@/lib/api-client";
import { queryKeys } from "@/lib/queryKeys";

type Data =
  paths["/api/v1/sessions/{session_id}/ttfb"]["get"]["responses"]["200"]["content"]["application/json"];

export function useTtfb(id: string, opts: { enabled?: boolean } = {}) {
  return useQuery<Data>({
    queryKey: queryKeys.sessions.ttfb(id),
    queryFn: () =>
      unwrap(
        apiClient.GET("/api/v1/sessions/{session_id}/ttfb", {
          params: { path: { session_id: id } },
        }),
      ),
    enabled: opts.enabled ?? Boolean(id),
    staleTime: 60_000,
  });
}

"use client";

import { useQuery } from "@tanstack/react-query";

import { apiClient, unwrap } from "@/lib/api-client";
import type { paths } from "@/lib/api-client";
import { queryKeys } from "@/lib/queryKeys";

type Data =
  paths["/api/v1/sessions/{session_id}/frequency"]["get"]["responses"]["200"]["content"]["application/json"];

export function useFrequency(id: string, opts: { enabled?: boolean } = {}) {
  return useQuery<Data>({
    queryKey: queryKeys.sessions.frequency(id),
    queryFn: () =>
      unwrap(
        apiClient.GET("/api/v1/sessions/{session_id}/frequency", {
          params: { path: { session_id: id } },
        }),
      ),
    enabled: opts.enabled ?? Boolean(id),
    staleTime: 60_000,
  });
}

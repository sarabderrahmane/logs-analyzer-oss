"use client";

import { useQuery } from "@tanstack/react-query";

import { apiClient, unwrap } from "@/lib/api-client";
import type { paths } from "@/lib/api-client";
import { queryKeys } from "@/lib/queryKeys";

type Data =
  paths["/api/v1/sessions/{session_id}/by-template"]["get"]["responses"]["200"]["content"]["application/json"];
type Query =
  paths["/api/v1/sessions/{session_id}/by-template"]["get"]["parameters"]["query"];

export function useByTemplate(
  id: string,
  opts: { enabled?: boolean; params?: Record<string, unknown> } = {},
) {
  const query = opts.params as Query;
  return useQuery<Data>({
    queryKey: queryKeys.sessions.byTemplate(id, opts.params),
    queryFn: () =>
      unwrap(
        apiClient.GET("/api/v1/sessions/{session_id}/by-template", {
          params: { path: { session_id: id }, query },
        }),
      ),
    enabled: opts.enabled ?? Boolean(id),
    staleTime: 60_000,
  });
}

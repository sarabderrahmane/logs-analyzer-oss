"use client";

import { useQuery } from "@tanstack/react-query";

import { apiClient, unwrap } from "@/lib/api-client";
import type { paths } from "@/lib/api-client";
import { queryKeys } from "@/lib/queryKeys";

type Query = NonNullable<
  paths["/api/v1/sessions/{session_id}/top-urls"]["get"]["parameters"]["query"]
>;
type Data =
  paths["/api/v1/sessions/{session_id}/top-urls"]["get"]["responses"]["200"]["content"]["application/json"];

export function useTopUrls(
  id: string,
  query: Query = {},
  opts: { enabled?: boolean } = {},
) {
  return useQuery<Data>({
    queryKey: queryKeys.sessions.topUrls(id, query),
    queryFn: () =>
      unwrap(
        apiClient.GET("/api/v1/sessions/{session_id}/top-urls", {
          params: { path: { session_id: id }, query },
        }),
      ),
    enabled: opts.enabled ?? Boolean(id),
    staleTime: 60_000,
  });
}

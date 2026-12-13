"use client";

/**
 * T-F-16 — Hook list paginée des sessions.
 *
 * Wrapper TanStack Query sur `GET /api/v1/sessions` typé via openapi-fetch.
 */

import { useQuery } from "@tanstack/react-query";

import { apiClient, unwrap } from "@/lib/api-client";
import type { paths } from "@/lib/api-client";
import { queryKeys } from "@/lib/queryKeys";

type Query = NonNullable<
  paths["/api/v1/sessions"]["get"]["parameters"]["query"]
>;
type Data =
  paths["/api/v1/sessions"]["get"]["responses"]["200"]["content"]["application/json"];

export function useSessions(filters: Query = {}) {
  return useQuery<Data>({
    queryKey: queryKeys.sessions.list(filters),
    queryFn: () =>
      unwrap(
        apiClient.GET("/api/v1/sessions", {
          params: { query: filters },
        }),
      ),
    staleTime: 60_000,
  });
}

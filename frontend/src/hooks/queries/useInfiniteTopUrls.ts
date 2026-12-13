"use client";

/**
 * T-F-32 — Infinite scroll sur top-urls.
 *
 * Le backend Phase 2 expose `Page[TopUrlRow]` avec
 * `{items, total, page, per_page, pages, has_next, has_prev}`.
 *
 * `useInfiniteQuery` avec `getNextPageParam` qui retourne `page + 1`
 * tant que `has_next` est true. La page initiale est 1 (convention
 * 1-indexed du backend).
 */

import { useInfiniteQuery } from "@tanstack/react-query";

import { apiClient, unwrap } from "@/lib/api-client";
import type { paths } from "@/lib/api-client";
import { queryKeys } from "@/lib/queryKeys";

type Query = NonNullable<
  paths["/api/v1/sessions/{session_id}/top-urls"]["get"]["parameters"]["query"]
>;
type Data =
  paths["/api/v1/sessions/{session_id}/top-urls"]["get"]["responses"]["200"]["content"]["application/json"];

export function useInfiniteTopUrls(
  id: string,
  query: Omit<Query, "page"> = {},
  opts: { enabled?: boolean } = {},
) {
  return useInfiniteQuery<Data, Error>({
    queryKey: queryKeys.sessions.topUrls(id, { ...query, infinite: true }),
    queryFn: ({ pageParam }) =>
      unwrap(
        apiClient.GET("/api/v1/sessions/{session_id}/top-urls", {
          params: {
            path: { session_id: id },
            query: { ...query, page: pageParam as number },
          },
        }),
      ),
    initialPageParam: 1,
    getNextPageParam: (lastPage) => {
      if (!lastPage) return undefined;
      const hasNext =
        typeof (lastPage as { has_next?: unknown }).has_next === "boolean"
          ? (lastPage as { has_next: boolean }).has_next
          : false;
      const page =
        typeof (lastPage as { page?: unknown }).page === "number"
          ? (lastPage as { page: number }).page
          : 1;
      return hasNext ? page + 1 : undefined;
    },
    enabled: opts.enabled ?? Boolean(id),
    staleTime: 60_000,
  });
}

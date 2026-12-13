"use client";

/**
 * T-F-29 / T-F-32 — Hook listing pour le workbench Explore.
 *
 * Wrapper minimal autour de `apiClient.GET("/api/v1/sessions/{id}/top-urls")`
 * mais accepte des `params` ouverts (provenant de `queryStateToParams`) pour
 * supporter les query params Phase 2 (`url_glob`, `url_regex`, `bot_family`,
 * `status_min/max`, `section`, `sort`, `page`, `per_page`).
 */

import { useQuery } from "@tanstack/react-query";

import { apiClient, unwrap } from "@/lib/api-client";
import type { paths } from "@/lib/api-client";
import { queryKeys } from "@/lib/queryKeys";

type Data =
  paths["/api/v1/sessions/{session_id}/top-urls"]["get"]["responses"]["200"]["content"]["application/json"];

export type ExploreParams = Record<string, string | number | undefined>;

export function useExploreTopUrls(
  sessionId: string,
  params: ExploreParams = {},
  opts: { enabled?: boolean } = {},
) {
  const cleaned = stripUndefined(params);
  return useQuery<Data>({
    queryKey: queryKeys.sessions.topUrls(sessionId, cleaned),
    queryFn: () =>
      unwrap(
        apiClient.GET("/api/v1/sessions/{session_id}/top-urls", {
          params: { path: { session_id: sessionId }, query: cleaned },
        }),
      ),
    enabled: opts.enabled ?? Boolean(sessionId),
    staleTime: 30_000,
  });
}

function stripUndefined<T extends Record<string, unknown>>(
  obj: T,
): Record<string, NonNullable<T[keyof T]>> {
  const out: Record<string, unknown> = {};
  for (const k of Object.keys(obj)) {
    const v = obj[k];
    if (v !== undefined && v !== null && v !== "") {
      out[k] = v;
    }
  }
  return out as Record<string, NonNullable<T[keyof T]>>;
}

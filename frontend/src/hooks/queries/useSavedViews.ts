"use client";

import { useQuery } from "@tanstack/react-query";

import { apiClient, unwrap } from "@/lib/api-client";
import type { paths } from "@/lib/api-client";

export type SavedView =
  paths["/api/v1/sessions/{session_id}/views"]["get"]["responses"]["200"]["content"]["application/json"][number];

const savedViewsKey = (sessionId: string) =>
  ["sessions", "detail", sessionId, "views"] as const;

export const savedViewsQueryKey = savedViewsKey;

export function useSavedViews(
  sessionId: string,
  opts: { enabled?: boolean } = {},
) {
  return useQuery<SavedView[]>({
    queryKey: savedViewsKey(sessionId),
    queryFn: () =>
      unwrap(
        apiClient.GET("/api/v1/sessions/{session_id}/views", {
          params: { path: { session_id: sessionId } },
        }),
      ),
    enabled: opts.enabled ?? Boolean(sessionId),
    staleTime: 30_000,
  });
}

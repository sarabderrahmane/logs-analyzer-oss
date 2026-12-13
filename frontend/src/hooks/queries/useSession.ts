"use client";

/**
 * T-F-16 — Hook GET /api/v1/sessions/{id} (snapshot d'une session).
 */

import { useQuery } from "@tanstack/react-query";

import { apiClient, unwrap } from "@/lib/api-client";
import type { paths } from "@/lib/api-client";
import { queryKeys } from "@/lib/queryKeys";

type Data =
  paths["/api/v1/sessions/{session_id}"]["get"]["responses"]["200"]["content"]["application/json"];

export function useSession(
  id: string,
  opts: { enabled?: boolean; initialData?: Data } = {},
) {
  return useQuery<Data>({
    queryKey: queryKeys.sessions.detail(id),
    queryFn: () =>
      unwrap(
        apiClient.GET("/api/v1/sessions/{session_id}", {
          params: { path: { session_id: id } },
        }),
      ),
    enabled: opts.enabled ?? Boolean(id),
    initialData: opts.initialData,
    staleTime: 30_000,
  });
}

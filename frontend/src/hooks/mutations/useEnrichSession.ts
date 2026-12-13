"use client";

/**
 * T-F-22 — Mutation POST /api/v1/sessions/{id}/enrich.
 *
 * Upload de pages CSV converti en `pages: [{url_path, page_template, ...}]`
 * pour calculer les orphans à partir d'une URL list connue.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";

import { apiClient, unwrap } from "@/lib/api-client";
import type { paths } from "@/lib/api-client";
import { queryKeys } from "@/lib/queryKeys";

type Body = NonNullable<
  paths["/api/v1/sessions/{session_id}/enrich"]["post"]["requestBody"]
>["content"]["application/json"];
type Data =
  paths["/api/v1/sessions/{session_id}/enrich"]["post"]["responses"]["200"]["content"]["application/json"];

export function useEnrichSession(sessionId: string) {
  const qc = useQueryClient();
  return useMutation<Data, Error, Body>({
    mutationFn: (body) =>
      unwrap(
        apiClient.POST("/api/v1/sessions/{session_id}/enrich", {
          params: { path: { session_id: sessionId } },
          body,
        }),
      ),
    onSuccess: () => {
      // Le calcul d'orphans dépend de l'enrichissement.
      qc.invalidateQueries({
        queryKey: queryKeys.sessions.orphans(sessionId),
      });
      qc.invalidateQueries({
        queryKey: queryKeys.sessions.stale(sessionId),
      });
      qc.invalidateQueries({
        queryKey: queryKeys.sessions.detail(sessionId),
      });
    },
  });
}

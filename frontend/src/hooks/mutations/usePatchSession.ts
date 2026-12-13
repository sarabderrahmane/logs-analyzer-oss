"use client";

/**
 * T-F-16 — Mutation PATCH /api/v1/sessions/{id}.
 *
 * Met à jour `label` / `site_url` ; les champs absents sont préservés.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";

import { apiClient, unwrap } from "@/lib/api-client";
import type { paths } from "@/lib/api-client";
import { queryKeys } from "@/lib/queryKeys";

type Body = NonNullable<
  paths["/api/v1/sessions/{session_id}"]["patch"]["requestBody"]
>["content"]["application/json"];
type Data =
  paths["/api/v1/sessions/{session_id}"]["patch"]["responses"]["200"]["content"]["application/json"];

export function usePatchSession(sessionId: string) {
  const qc = useQueryClient();
  return useMutation<Data, Error, Body>({
    mutationFn: (body) =>
      unwrap(
        apiClient.PATCH("/api/v1/sessions/{session_id}", {
          params: { path: { session_id: sessionId } },
          body,
        }),
      ),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.sessions.detail(sessionId) });
      qc.invalidateQueries({ queryKey: queryKeys.sessions.lists() });
    },
  });
}

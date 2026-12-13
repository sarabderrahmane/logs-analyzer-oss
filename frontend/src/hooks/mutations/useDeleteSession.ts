"use client";

/**
 * T-F-16 / T-F-22 — Mutation DELETE /api/v1/sessions/{id}.
 *
 * Invalide le cache `sessions.list` après succès. Soft delete côté backend.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";

import { apiClient, unwrap } from "@/lib/api-client";
import type { paths } from "@/lib/api-client";
import { queryKeys } from "@/lib/queryKeys";

type Data =
  paths["/api/v1/sessions/{session_id}"]["delete"]["responses"]["200"]["content"]["application/json"];

export function useDeleteSession() {
  const qc = useQueryClient();
  return useMutation<Data, Error, string>({
    mutationFn: (sessionId) =>
      unwrap(
        apiClient.DELETE("/api/v1/sessions/{session_id}", {
          params: { path: { session_id: sessionId } },
        }),
      ),
    onSuccess: (_data, sessionId) => {
      qc.invalidateQueries({ queryKey: queryKeys.sessions.lists() });
      qc.invalidateQueries({ queryKey: queryKeys.sessions.detail(sessionId) });
    },
  });
}

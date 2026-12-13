"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";

import { apiClient, unwrap } from "@/lib/api-client";
import type { paths } from "@/lib/api-client";
import { savedViewsQueryKey } from "@/hooks/queries/useSavedViews";

type Body =
  paths["/api/v1/sessions/{session_id}/views"]["post"]["requestBody"]["content"]["application/json"];
type Data =
  paths["/api/v1/sessions/{session_id}/views"]["post"]["responses"]["201"]["content"]["application/json"];

export function useSaveView(sessionId: string) {
  const qc = useQueryClient();
  return useMutation<Data, Error, Body>({
    mutationFn: (body) =>
      unwrap(
        apiClient.POST("/api/v1/sessions/{session_id}/views", {
          params: { path: { session_id: sessionId } },
          body,
        }),
      ),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: savedViewsQueryKey(sessionId) });
    },
  });
}

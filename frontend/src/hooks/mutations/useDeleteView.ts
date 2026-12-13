"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";

import { apiClient } from "@/lib/api-client";
import { savedViewsQueryKey } from "@/hooks/queries/useSavedViews";

export function useDeleteView(sessionId: string) {
  const qc = useQueryClient();
  return useMutation<void, Error, string>({
    mutationFn: async (viewId) => {
      const { response, error } = await apiClient.DELETE(
        "/api/v1/sessions/{session_id}/views/{view_id}",
        {
          params: {
            path: { session_id: sessionId, view_id: viewId },
          },
        },
      );
      if (!response.ok) {
        const msg =
          typeof error === "object" && error && "detail" in error
            ? String((error as { detail: unknown }).detail)
            : `HTTP ${response.status}`;
        throw new Error(msg);
      }
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: savedViewsQueryKey(sessionId) });
    },
  });
}

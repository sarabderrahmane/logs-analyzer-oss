"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";

import { apiClient, unwrap } from "@/lib/api-client";
import type { paths } from "@/lib/api-client";
import { savedViewsQueryKey } from "@/hooks/queries/useSavedViews";

type PatchBody =
  paths["/api/v1/sessions/{session_id}/views/{view_id}"]["patch"]["requestBody"]["content"]["application/json"];
type Data =
  paths["/api/v1/sessions/{session_id}/views/{view_id}"]["patch"]["responses"]["200"]["content"]["application/json"];

export interface UpdateViewVars {
  viewId: string;
  patch: PatchBody;
}

export function useUpdateView(sessionId: string) {
  const qc = useQueryClient();
  return useMutation<Data, Error, UpdateViewVars>({
    mutationFn: ({ viewId, patch }) =>
      unwrap(
        apiClient.PATCH("/api/v1/sessions/{session_id}/views/{view_id}", {
          params: { path: { session_id: sessionId, view_id: viewId } },
          body: patch,
        }),
      ),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: savedViewsQueryKey(sessionId) });
    },
  });
}

"use client";

/**
 * T-F-16 — Mutation POST /api/v1/sessions (création).
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";

import { apiClient, unwrap } from "@/lib/api-client";
import type { paths } from "@/lib/api-client";
import { queryKeys } from "@/lib/queryKeys";

type Body = NonNullable<
  paths["/api/v1/sessions"]["post"]["requestBody"]
>["content"]["application/json"];
type Data =
  paths["/api/v1/sessions"]["post"]["responses"]["201"]["content"]["application/json"];

export function useCreateSession() {
  const qc = useQueryClient();
  return useMutation<Data, Error, Body>({
    mutationFn: (body) =>
      unwrap(apiClient.POST("/api/v1/sessions", { body })),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.sessions.lists() });
    },
  });
}

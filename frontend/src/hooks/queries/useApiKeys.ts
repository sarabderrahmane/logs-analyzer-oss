"use client";

/**
 * T-F-52 — API keys (settings → integration audit-seo etc).
 *
 * Endpoints prévus (T-B-50) :
 *   GET    /api/v1/api-keys                 → { items: ApiKey[] }
 *   POST   /api/v1/api-keys                 → { key: ApiKey, secret: string }  // copy-once
 *   DELETE /api/v1/api-keys/{id}            → 204
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  type Unavailable,
  fetchJsonOrUnavailable,
  fetchJsonStrict,
  isUnavailable,
} from "@/lib/queries";

export interface ApiKey {
  id: string;
  name: string;
  prefix: string;
  scopes: string[];
  created_at: string;
  last_used_at?: string | null;
}

export function useApiKeys() {
  return useQuery<{ items: ApiKey[] } | Unavailable>({
    queryKey: ["api-keys"],
    queryFn: () =>
      fetchJsonOrUnavailable<{ items: ApiKey[] }>("/api/v1/api-keys"),
    staleTime: 30_000,
    retry: false,
  });
}

export function useCreateApiKey() {
  const qc = useQueryClient();
  return useMutation<
    { key: ApiKey; secret: string },
    Error,
    { name: string; scopes: string[] }
  >({
    mutationFn: (body) =>
      fetchJsonStrict<{ key: ApiKey; secret: string }>("/api/v1/api-keys", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["api-keys"] }),
  });
}

export function useRevokeApiKey() {
  const qc = useQueryClient();
  return useMutation<unknown, Error, string>({
    mutationFn: (id) =>
      fetchJsonStrict(`/api/v1/api-keys/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["api-keys"] }),
  });
}

/** @deprecated Utiliser ``isUnavailable`` depuis ``@/lib/queries``. */
export const isApiKeysUnavailable = isUnavailable;

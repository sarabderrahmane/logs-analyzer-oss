"use client";

/**
 * T-F-51 — Hooks Integrations (Slack / Email / Webhook).
 *
 * Backend prévu (T-B-52) :
 *   GET    /api/v1/integrations         → { items: Integration[] }
 *   POST   /api/v1/integrations         → Integration (create)
 *   PATCH  /api/v1/integrations/{id}    → Integration (update)
 *   DELETE /api/v1/integrations/{id}    → 204
 *   POST   /api/v1/integrations/{id}/test → { ok: boolean, detail?: string }
 *
 * 404 / network → unavailable. Autres statuts (401/403/422/500) →
 * error state pour diagnostic.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  type Unavailable,
  fetchJsonOrUnavailable,
  fetchJsonStrict,
  isUnavailable,
} from "@/lib/queries";

export type IntegrationType = "slack" | "email" | "webhook";
export type IntegrationStatus = "connected" | "error" | "pending";

export interface Integration {
  id: string;
  type: IntegrationType;
  label: string;
  status: IntegrationStatus;
  /** Secret masqué après save (jamais renvoyé en clair). */
  config_preview: Record<string, string>;
  last_test_at?: string | null;
  last_test_ok?: boolean | null;
}

export function useIntegrations() {
  return useQuery<{ items: Integration[] } | Unavailable>({
    queryKey: ["integrations"],
    queryFn: () =>
      fetchJsonOrUnavailable<{ items: Integration[] }>("/api/v1/integrations"),
    staleTime: 30_000,
    retry: false,
  });
}

interface CreatePayload {
  type: IntegrationType;
  label: string;
  config: Record<string, string>;
}

export function useCreateIntegration() {
  const qc = useQueryClient();
  return useMutation<Integration, Error, CreatePayload>({
    mutationFn: (body) =>
      fetchJsonStrict<Integration>("/api/v1/integrations", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["integrations"] }),
  });
}

export function useDeleteIntegration() {
  const qc = useQueryClient();
  return useMutation<unknown, Error, string>({
    mutationFn: (id) =>
      fetchJsonStrict(`/api/v1/integrations/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["integrations"] }),
  });
}

export function useTestIntegration(id: string) {
  return useMutation<{ ok: boolean; detail?: string }, Error, void>({
    mutationFn: () =>
      fetchJsonStrict(`/api/v1/integrations/${id}/test`, { method: "POST" }),
  });
}

/** @deprecated Utiliser ``isUnavailable`` depuis ``@/lib/queries``. */
export const isIntegrationsUnavailable = isUnavailable;

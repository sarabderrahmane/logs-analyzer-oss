"use client";

/**
 * T-F-54 — Hook pour récupérer l'audit log d'une session.
 *
 * Backend prévu (Phase 4) :
 *   GET /api/v1/sessions/{id}/audit?action=&target_type=&since=&until=&page=
 *   → { items: AuditEntry[], total: number, page: number, per_page: number }
 *
 * Si endpoint absent (404 / network) → unavailable (fallback empty state).
 * 401/403/500 bubble en error state pour diagnostiquer.
 */
import { useQuery } from "@tanstack/react-query";

import {
  type Unavailable,
  fetchJsonOrUnavailable,
  isUnavailable,
} from "@/lib/queries";

export interface AuditEntry {
  id: string;
  timestamp: string;
  actor: string | null;
  action: string;
  target_type: string;
  target_id: string | null;
  detail: Record<string, unknown> | null;
}

export interface AuditFilters {
  action?: string;
  target_type?: string;
  since?: string;
  until?: string;
  page?: number;
}

export interface AuditPayload {
  items: AuditEntry[];
  total: number;
  page: number;
  per_page: number;
}

export function useAuditLog(sessionId: string, filters: AuditFilters = {}) {
  const params = new URLSearchParams();
  if (filters.action) params.set("action", filters.action);
  if (filters.target_type) params.set("target_type", filters.target_type);
  if (filters.since) params.set("since", filters.since);
  if (filters.until) params.set("until", filters.until);
  if (filters.page !== undefined) params.set("page", String(filters.page));
  const qs = params.toString();
  const url = `/api/v1/sessions/${sessionId}/audit${qs ? `?${qs}` : ""}`;
  return useQuery<AuditPayload | Unavailable>({
    queryKey: ["audit-log", sessionId, filters],
    queryFn: ({ signal }) => fetchJsonOrUnavailable<AuditPayload>(url, { signal }),
    enabled: Boolean(sessionId),
    staleTime: 30_000,
    retry: false,
  });
}

/** @deprecated Utiliser ``isUnavailable`` depuis ``@/lib/queries``. */
export const isAuditUnavailable = isUnavailable;

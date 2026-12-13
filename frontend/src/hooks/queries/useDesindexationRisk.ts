"use client";

/**
 * EXT-A — Hook désindexation-risk : URLs > 130j sans hit Googlebot.
 *
 * Backend endpoint Phase 3 (à venir). Schéma cible :
 *   { total: number, items: [{ url, last_seen_googlebot, days_since, hits_30d }] }
 *
 * Si l'endpoint n'existe pas (404/5xx), on retombe sur `{ total: 0, items: [] }`
 * pour ne pas casser l'UI. Le composant consommateur affichera un état
 * gracieux ("Disponible dès la livraison Phase 3 backend").
 */
import { useQuery } from "@tanstack/react-query";

import { queryKeys } from "@/lib/queryKeys";

export interface DesindexationRiskItem {
  url: string;
  last_seen_googlebot: string | null;
  days_since: number;
  hits_30d?: number;
  template?: string | null;
}

export interface DesindexationRiskResponse {
  total: number;
  items: DesindexationRiskItem[];
  /** Présent si l'endpoint backend n'est pas (encore) disponible. */
  unavailable?: true;
}

const KEY = "desindexation-risk" as const;

async function fetchRisk(
  sessionId: string,
  signal?: AbortSignal,
): Promise<DesindexationRiskResponse> {
  try {
    const res = await fetch(
      `/api/v1/sessions/${encodeURIComponent(sessionId)}/desindexation-risk`,
      { signal, cache: "no-store" },
    );
    if (!res.ok) {
      return { total: 0, items: [], unavailable: true };
    }
    const json = (await res.json()) as DesindexationRiskResponse;
    return json;
  } catch {
    return { total: 0, items: [], unavailable: true };
  }
}

export function useDesindexationRisk(
  sessionId: string,
  opts: { enabled?: boolean } = {},
) {
  return useQuery<DesindexationRiskResponse>({
    queryKey: [...queryKeys.sessions.detail(sessionId), KEY],
    queryFn: ({ signal }) => fetchRisk(sessionId, signal),
    enabled: opts.enabled ?? Boolean(sessionId),
    staleTime: 60_000,
    retry: false,
  });
}

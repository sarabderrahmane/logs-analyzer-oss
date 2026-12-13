"use client";

/**
 * T-F-47 / Phase 3.1 — Hooks pour la page Spoof Radar.
 *
 * Consomme le backend `GET /api/v1/sessions/{id}/ai-bots/spoof-radar`
 * (T-B-42) :
 *   → {
 *       suspects: [{ client_ip, family, hits, score, reasons,
 *                    inconclusive_hits }],
 *       total_suspect_hits: number,
 *     }
 *
 * Phase 3.1 : `inconclusive_hits` expose les hits dont l'authenticité
 * n'a pas pu être tranchée (timeout DNS, IP privée, ranges non chargées)
 * — de l'incertitude à afficher, pas du spoof avéré.
 *
 * Si endpoint absent (session pas prête, backend down) → unavailable.
 */
import { useQuery } from "@tanstack/react-query";

import { queryKeys } from "@/lib/queryKeys";

export interface SpoofItem {
  /** Famille de bot annoncée par le User-Agent (ex. "gptbot"). */
  family: string;
  client_ip: string;
  hits: number;
  /** Score 0-100 — plus haut = plus suspect. */
  score: number;
  /** Codes raisons du score (ip_outside_official_range, ...). */
  reasons: string[];
  /** Phase 3.1 — hits restés indéterminés pour cette IP. */
  inconclusive_hits: number;
}

interface Unavailable {
  unavailable: true;
}

export interface SpoofRadarPayload {
  items: SpoofItem[];
  total_suspect_hits: number;
}

interface RawSuspect {
  client_ip?: string;
  family?: string;
  hits?: number;
  score?: number;
  reasons?: string[];
  inconclusive_hits?: number;
}

interface RawPayload {
  suspects?: RawSuspect[];
  total_suspect_hits?: number;
}

async function fetchSpoofRadar(
  url: string,
  signal?: AbortSignal,
): Promise<SpoofRadarPayload | Unavailable> {
  try {
    const res = await fetch(url, { signal, cache: "no-store" });
    if (!res.ok) return { unavailable: true };
    const raw = (await res.json()) as RawPayload;
    const items: SpoofItem[] = (raw.suspects ?? []).map((s) => ({
      family: s.family ?? "unknown",
      client_ip: s.client_ip ?? "",
      hits: s.hits ?? 0,
      score: s.score ?? 0,
      reasons: s.reasons ?? [],
      inconclusive_hits: s.inconclusive_hits ?? 0,
    }));
    return {
      items,
      total_suspect_hits:
        raw.total_suspect_hits ??
        items.reduce((acc, it) => acc + it.hits, 0),
    };
  } catch {
    return { unavailable: true };
  }
}

export function useSpoofRadar(sessionId: string) {
  return useQuery<SpoofRadarPayload | Unavailable>({
    queryKey: [...queryKeys.sessions.detail(sessionId), "spoof-radar"],
    queryFn: ({ signal }) =>
      fetchSpoofRadar(
        `/api/v1/sessions/${sessionId}/ai-bots/spoof-radar`,
        signal,
      ),
    enabled: Boolean(sessionId),
    staleTime: 60_000,
    retry: false,
  });
}

export function isSpoofUnavailable<T>(
  d: T | Unavailable | undefined,
): d is Unavailable {
  return Boolean(d && typeof d === "object" && "unavailable" in d);
}

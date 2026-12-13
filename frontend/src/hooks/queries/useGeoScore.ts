"use client";

/**
 * EXT-B — Hook GEO/AEO Score (visibilité dans les LLM).
 *
 * Backend Phase 3 endpoint /geo-score → { score: 0-100, breakdown: { bot → score },
 * top_urls: [{url, hits_by_bot}] }. Si non livré, fallback unavailable.
 */
import { useQuery } from "@tanstack/react-query";

import { queryKeys } from "@/lib/queryKeys";

export interface GeoBotBreakdown {
  bot: string;
  hits: number;
  unique_urls: number;
  /** Sub-score 0-100 pour ce bot. */
  score: number;
}

export interface GeoTopUrl {
  url: string;
  total_llm_hits: number;
  by_bot: Record<string, number>;
}

export interface GeoScoreResponse {
  score: number;
  breakdown: GeoBotBreakdown[];
  top_urls: GeoTopUrl[];
  unavailable?: true;
}

const KEY = "geo-score" as const;

async function fetchGeo(
  sessionId: string,
  signal?: AbortSignal,
): Promise<GeoScoreResponse> {
  try {
    const res = await fetch(
      `/api/v1/sessions/${encodeURIComponent(sessionId)}/geo-score`,
      { signal, cache: "no-store" },
    );
    if (!res.ok) {
      return { score: 0, breakdown: [], top_urls: [], unavailable: true };
    }
    const raw = (await res.json()) as Partial<GeoScoreResponse> & {
      // Le backend EXT-B retourne ``breakdown`` comme dict {bot: hits}
      // sans unique_urls/score. On normalise ici en array pour matcher
      // le contrat front (cf composant GeoScoreClient).
      breakdown?: GeoBotBreakdown[] | Record<string, number>;
    };
    let breakdown: GeoBotBreakdown[] = [];
    if (Array.isArray(raw.breakdown)) {
      breakdown = raw.breakdown;
    } else if (raw.breakdown && typeof raw.breakdown === "object") {
      breakdown = Object.entries(raw.breakdown).map(([bot, hits]) => ({
        bot,
        hits: typeof hits === "number" ? hits : 0,
        unique_urls: 0,
        score: 0,
      }));
    }
    return {
      score: typeof raw.score === "number" ? raw.score : 0,
      breakdown,
      top_urls: Array.isArray(raw.top_urls) ? raw.top_urls : [],
    };
  } catch {
    return { score: 0, breakdown: [], top_urls: [], unavailable: true };
  }
}

export function useGeoScore(
  sessionId: string,
  opts: { enabled?: boolean } = {},
) {
  return useQuery<GeoScoreResponse>({
    queryKey: [...queryKeys.sessions.detail(sessionId), KEY],
    queryFn: ({ signal }) => fetchGeo(sessionId, signal),
    enabled: opts.enabled ?? Boolean(sessionId),
    staleTime: 60_000,
    retry: false,
  });
}

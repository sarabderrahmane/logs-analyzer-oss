"use client";

/**
 * T-F-29 — Aggregations live pour le workbench Explore.
 *
 * Branche en parallèle 4 endpoints existants :
 *   - /sessions/{id}/stats     → total hits, total URLs, window
 *   - /sessions/{id}/bots      → top bot families + verified vs spoofed
 *   - /sessions/{id}/waste     → crawl waste (status>=400, redirects, …)
 *   - /sessions/{id}/by-template → top 5 templates
 *
 * Pas de filtrage backend par `params` en V1 (les endpoints stats / bots
 * agrégent toujours sur la session entière). On expose tout de même les
 * params pour préparer un futur (T-B-29 a déjà étendu `top-urls` pour
 * accepter url_glob/url_regex/section, mais stats reste session-wide).
 *
 * Le panneau frontend `AggregationsPanel` consomme ce hook et applique
 * un debounce 300ms sur `params` avant le fetch (cf useDebouncedValue).
 */

import { useStats } from "./useStats";
import { useBots } from "./useBots";
import { useWaste } from "./useWaste";
import { useByTemplate } from "./useByTemplate";

export interface UseExploreAggregationsOptions {
  enabled?: boolean;
}

export function useExploreAggregations(
  sessionId: string,
  // params segmentent les agrégations compatibles backend.
  params: Record<string, unknown> = {},
  opts: UseExploreAggregationsOptions = {},
) {
  const enabled = opts.enabled ?? Boolean(sessionId);
  const stats = useStats(sessionId, { enabled });
  const bots = useBots(sessionId, { enabled });
  const waste = useWaste(sessionId, {}, { enabled });
  const byTemplate = useByTemplate(sessionId, { enabled, params });

  const isLoading =
    stats.isLoading || bots.isLoading || waste.isLoading || byTemplate.isLoading;
  const isError =
    stats.isError || bots.isError || waste.isError || byTemplate.isError;

  return {
    stats: stats.data,
    bots: bots.data,
    waste: waste.data,
    byTemplate: byTemplate.data,
    isLoading,
    isError,
  };
}

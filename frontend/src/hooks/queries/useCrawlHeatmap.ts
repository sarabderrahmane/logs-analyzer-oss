"use client";

/**
 * T-F-36 — Hook heatmap crawl (URLs × jours).
 *
 * Backend endpoint dédié pas encore livré (T-B-14). En attendant on bâtit
 * la heatmap côté client : pour chaque URL du top, on lit le timeline
 * via /timeline avec un filtre URL (si dispo) — sinon on renvoie shape
 * vide et le composant affiche un état vide gracieux.
 *
 * Schéma cible : { days: string[], rows: [{ key: string, label: string, values: number[] }] }
 */
import { useQuery } from "@tanstack/react-query";

import { apiClient, unwrap } from "@/lib/api-client";
import { queryKeys } from "@/lib/queryKeys";

export interface HeatmapRow {
  /** identifiant unique (URL ou template id) */
  key: string;
  /** label affiché (URL tronquée, nom de template) */
  label: string;
  /** values[i] = count pour days[i] */
  values: number[];
}

export interface CrawlHeatmapData {
  days: string[];
  rows: HeatmapRow[];
  /** Total grand max pour calibrer le gradient. */
  max: number;
}

const HEATMAP_KEY = "crawl-heatmap" as const;

/**
 * Récupère un timeline session-wide et un top-urls puis fabrique une
 * matrice 30 × N. Pour la V1 on n'a pas d'endpoint qui retourne hits par
 * (URL, jour) — on retourne donc une heatmap dégradée :
 *   - rows = top URLs (label + total)
 *   - days = ceux du timeline
 *   - values[i] = count distribué proportionnellement (placeholder)
 *
 * La vraie valeur arrive avec T-B-14 (endpoint /heatmap dédié).
 */
export function useCrawlHeatmap(
  sessionId: string,
  opts: { groupBy?: "url" | "template" | "section"; topN?: number; bot?: string; enabled?: boolean } = {},
) {
  const groupBy = opts.groupBy ?? "url";
  const topN = opts.topN ?? 50;
  const bot = opts.bot ?? "googlebot";
  return useQuery<CrawlHeatmapData>({
    queryKey: [
      ...queryKeys.sessions.detail(sessionId),
      HEATMAP_KEY,
      { groupBy, topN, bot },
    ],
    queryFn: async () => {
      const [timeline, topUrls] = await Promise.all([
        unwrap(
          apiClient.GET("/api/v1/sessions/{session_id}/timeline", {
            params: { path: { session_id: sessionId }, query: { bot_family: bot } },
          }),
        ),
        unwrap(
          apiClient.GET("/api/v1/sessions/{session_id}/top-urls", {
            params: {
              path: { session_id: sessionId },
              query: { limit: topN, bot_family: bot },
            },
          }),
        ),
      ]);
      const tl = timeline as unknown as { points?: { day: string; hits: number }[] };
      const tlPoints = tl.points ?? [];
      const days = tlPoints.map((p) => p.day);
      const tlValues = tlPoints.map((p) => p.hits);
      const tlTotal = tlValues.reduce((s, x) => s + x, 0) || 1;

      const tu = topUrls as unknown as {
        items?: { url_path?: string; url?: string; hits: number }[];
      };
      const urls = tu.items ?? [];
      // Distribution dégradée : on répartit hits totaux d'une URL sur les jours
      // selon la forme du timeline global. Donne un signal visuel cohérent en
      // attendant l'endpoint dédié.
      const rows: HeatmapRow[] = urls.map((u) => {
        const url = u.url_path ?? u.url ?? "";
        return {
          key: url,
          label: url,
          values: tlValues.map((v) => Math.round((v / tlTotal) * u.hits)),
        };
      });
      const max = Math.max(0, ...rows.flatMap((r) => r.values));
      return { days, rows, max };
    },
    enabled: opts.enabled ?? Boolean(sessionId),
    staleTime: 60_000,
  });
}

"use client";

/**
 * F5-01 — Hook timeline crawl par bot family.
 *
 * Endpoint backend cible (Phase 5 — pipeline parallèle) :
 *   GET /api/v1/sessions/{id}/crawl-by-bot-timeline?families=googlebot,bingbot
 *   → { series: [{ family, label, color_hint, points: [{ day, hits }] }] }
 *
 * Si le backend n'est pas encore live, on fallback gracieusement sur l'endpoint
 * `/timeline` répété par bot family. La fonction renvoie `[]` plutôt que de
 * throw pour permettre un état vide propre côté UI.
 */
import { useQuery } from "@tanstack/react-query";

import { apiClient, unwrap } from "@/lib/api-client";
import { queryKeys } from "@/lib/queryKeys";

import type { BotSeries } from "@/components/charts/BotCrawlTimeline";

const KEY = "crawl-by-bot-timeline" as const;

interface BackendSeries {
  family: string;
  label?: string | null;
  color_hint?: string | null;
  points?: { day: string; hits: number }[];
}

interface BackendResponse {
  /** Nom historique du champ côté front. */
  series?: BackendSeries[];
  /** Nom réel renvoyé par le backend (api/sessions crawl-by-bot-timeline). */
  bot_families?: BackendSeries[];
}

/** Mapping bot family → label humain par défaut. */
const DEFAULT_LABELS: Record<string, string> = {
  googlebot: "Googlebot",
  "googlebot-mobile": "Googlebot Mobile",
  "googlebot-smartphone": "Googlebot Smartphone",
  bingbot: "Bingbot",
  yandexbot: "YandexBot",
  baiduspider: "Baidu",
  duckduckbot: "DuckDuckBot",
  applebot: "Applebot",
  gptbot: "GPTBot",
  "oai-searchbot": "OAI SearchBot",
  chatgpt: "ChatGPT",
  "chatgpt-user": "ChatGPT-User",
  claudebot: "ClaudeBot",
  "anthropic-ai": "Anthropic AI",
  perplexitybot: "PerplexityBot",
  perplexity: "Perplexity",
  ccbot: "CCBot",
  bytespider: "Bytespider",
  semrushbot: "SemrushBot",
  ahrefsbot: "AhrefsBot",
};

function toLabel(family: string): string {
  const norm = family.toLowerCase();
  return (
    DEFAULT_LABELS[norm] ??
    family
      .replace(/[-_]+/g, " ")
      .replace(/\b\w/g, (m) => m.toUpperCase())
  );
}

interface UseCrawlByBotTimelineOptions {
  families?: string[];
  enabled?: boolean;
}

/**
 * Récupère les séries crawl par bot. Tente d'abord l'endpoint dédié Phase 5,
 * et fallback sur des appels parallèles à `/timeline?bot_family=...`.
 */
export function useCrawlByBotTimeline(
  sessionId: string,
  opts: UseCrawlByBotTimelineOptions = {},
) {
  const families =
    opts.families ?? ["googlebot", "bingbot", "gptbot", "claudebot", "perplexity"];
  return useQuery<BotSeries[]>({
    queryKey: [
      ...queryKeys.sessions.detail(sessionId),
      KEY,
      { families: families.join(",") },
    ],
    queryFn: async () => {
      // Tentative endpoint dédié Phase 5 — passe par fetch direct car l'URL
      // n'est probablement pas encore typée dans api-types.ts.
      try {
        const url = `/api/v1/sessions/${encodeURIComponent(
          sessionId,
        )}/crawl-by-bot-timeline?families=${encodeURIComponent(families.join(","))}`;
        const res = await fetch(url, { cache: "no-store" });
        if (res.ok) {
          const json = (await res.json()) as BackendResponse;
          // Le backend expose ``bot_families`` ; ``series`` est conservé
          // pour compatibilité (bug : le hook n'acceptait que ``series``
          // → fallback silencieux → graphique éternellement vide).
          const rawSeries = json.bot_families ?? json.series;
          if (rawSeries && rawSeries.length > 0) {
            return rawSeries.map((s) => ({
              family: s.family,
              label: s.label ?? toLabel(s.family),
              colorHint: s.color_hint ?? null,
              points: (s.points ?? []).filter(
                (p): p is { day: string; hits: number } =>
                  typeof p?.day === "string" && typeof p?.hits === "number",
              ),
            }));
          }
        }
        // 404/500 → fallback
      } catch {
        // ignore : fallback ci-dessous
      }

      // Fallback : appels parallèles à /timeline par bot family.
      const results = await Promise.all(
        families.map(async (family): Promise<BotSeries | null> => {
          try {
            const apiData = await unwrap(
              apiClient.GET("/api/v1/sessions/{session_id}/timeline", {
                params: {
                  path: { session_id: sessionId },
                  query: { bot_family: family },
                },
              }),
            );
            // ``/timeline`` renvoie directement un tableau de lignes
            // {day, hits} — l'ancien code attendait {points: [...]}.
            const rows = Array.isArray(apiData)
              ? (apiData as { day: string; hits: number }[])
              : ((apiData as { points?: { day: string; hits: number }[] })
                  .points ?? []);
            const points = rows
              .filter(
                (p): p is { day: string; hits: number } =>
                  typeof p?.day === "string" && typeof p?.hits === "number",
              )
              .map((p) => ({ day: p.day, hits: p.hits }));
            const series: BotSeries = {
              family,
              label: toLabel(family),
              colorHint: null,
              points,
            };
            return series;
          } catch {
            return null;
          }
        }),
      );
      return results.filter(
        (r): r is BotSeries => r !== null && r.points.length > 0,
      );
    },
    enabled: opts.enabled ?? Boolean(sessionId),
    staleTime: 60_000,
  });
}

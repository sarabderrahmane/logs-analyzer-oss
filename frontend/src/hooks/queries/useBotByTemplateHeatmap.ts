"use client";

import { useQuery } from "@tanstack/react-query";

import { queryKeys } from "@/lib/queryKeys";

export interface BotByTemplateHeatmapData {
  rows: { bot_family: string }[];
  cols: { template: string }[];
  cells: { row_idx: number; col_idx: number; hits: number }[];
  unavailable?: boolean;
}

const KEY = "bot-by-template-heatmap" as const;

const FALLBACK: BotByTemplateHeatmapData = {
  rows: [],
  cols: [],
  cells: [],
  unavailable: true,
};

export function useBotByTemplateHeatmap(
  sessionId: string,
  opts: { maxBots?: number; maxTemplates?: number } = {},
) {
  const params = new URLSearchParams();
  if (opts.maxBots) params.set("max_bots", String(opts.maxBots));
  if (opts.maxTemplates) params.set("max_templates", String(opts.maxTemplates));
  return useQuery<BotByTemplateHeatmapData>({
    queryKey: [
      ...queryKeys.sessions.detail(sessionId),
      KEY,
      params.toString(),
    ],
    queryFn: async () => {
      try {
        const url = `/api/v1/sessions/${encodeURIComponent(
          sessionId,
        )}/bot-by-template-heatmap${params.toString() ? `?${params.toString()}` : ""}`;
        const res = await fetch(url, { cache: "no-store" });
        if (!res.ok) return FALLBACK;
        const json = (await res.json()) as Partial<BotByTemplateHeatmapData>;
        return {
          rows: json.rows ?? [],
          cols: json.cols ?? [],
          cells: json.cells ?? [],
        };
      } catch {
        return FALLBACK;
      }
    },
    staleTime: 60_000,
    enabled: Boolean(sessionId),
  });
}

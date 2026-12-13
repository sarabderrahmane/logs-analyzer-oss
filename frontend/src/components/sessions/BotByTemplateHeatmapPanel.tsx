"use client";

/**
 * F5-06 — Wrapper.
 */
import { useRouter } from "next/navigation";

import { BotByTemplateHeatmap } from "@/components/charts/BotByTemplateHeatmap";
import { ChartEmptyHint } from "@/components/charts/ChartEmptyHint";
import { Skeleton } from "@/components/ui";
import { useBotByTemplateHeatmap } from "@/hooks/queries/useBotByTemplateHeatmap";

export interface BotByTemplateHeatmapPanelProps {
  sessionId: string;
}

export function BotByTemplateHeatmapPanel({
  sessionId,
}: BotByTemplateHeatmapPanelProps) {
  const router = useRouter();
  const { data, isLoading } = useBotByTemplateHeatmap(sessionId, {
    maxBots: 12,
    maxTemplates: 20,
  });

  if (isLoading) {
    return <Skeleton className="h-[280px] rounded-md" />;
  }
  if (!data || data.unavailable) {
    return <ChartEmptyHint subject="La heatmap Bot × Template" />;
  }
  return (
    <BotByTemplateHeatmap
      rows={data.rows}
      cols={data.cols}
      cells={data.cells}
      onCellClick={(botFamily, template) => {
        const params = new URLSearchParams({ bot_family: botFamily });
        if (template) params.set("url_glob", `${template}%`);
        router.push(`/sessions/${sessionId}/tools/explore#${params.toString()}`);
      }}
    />
  );
}

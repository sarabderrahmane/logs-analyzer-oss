"use client";

/**
 * F5-03 — Wrapper CrawlRatioByTemplate.
 */
import { ChartEmptyHint } from "@/components/charts/ChartEmptyHint";
import { CrawlRatioByTemplate } from "@/components/charts/CrawlRatioByTemplate";
import { Skeleton } from "@/components/ui";
import { useCrawlRatioByTemplate } from "@/hooks/queries/useCrawlRatioByTemplate";
import type { SegmentBackendParams } from "@/lib/segments";

export interface CrawlRatioByTemplatePanelProps {
  sessionId: string;
  segmentParams?: SegmentBackendParams;
}

export function CrawlRatioByTemplatePanel({
  sessionId,
  segmentParams = {},
}: CrawlRatioByTemplatePanelProps) {
  const { data, isLoading } = useCrawlRatioByTemplate(sessionId, segmentParams);

  if (isLoading) {
    return <Skeleton className="h-[200px] rounded-md" />;
  }
  if (!data || data.unavailable) {
    return <ChartEmptyHint subject="Le ratio crawl par template" />;
  }
  return <CrawlRatioByTemplate rows={data.templates} />;
}

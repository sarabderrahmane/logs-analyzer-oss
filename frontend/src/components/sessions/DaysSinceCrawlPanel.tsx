"use client";

/**
 * F5-04 — Panel wrapper qui consomme le hook + monte le composant.
 *
 * Affiché sur la page session detail comme nouvelle SectionCard.
 * Fallback gracieux si endpoint Phase 5 backend pas encore live.
 */
import { ChartEmptyHint } from "@/components/charts/ChartEmptyHint";
import { DaysSinceCrawlHistogram } from "@/components/charts/DaysSinceCrawlHistogram";
import { Skeleton } from "@/components/ui";
import { useDaysSinceCrawlHistogram } from "@/hooks/queries/useDaysSinceCrawlHistogram";
import type { SegmentBackendParams } from "@/lib/segments";

export interface DaysSinceCrawlPanelProps {
  sessionId: string;
  segmentParams?: SegmentBackendParams;
}

export function DaysSinceCrawlPanel({
  sessionId,
  segmentParams = {},
}: DaysSinceCrawlPanelProps) {
  const { data, isLoading } = useDaysSinceCrawlHistogram(sessionId, segmentParams);

  if (isLoading) {
    return <Skeleton className="h-[260px] rounded-md" />;
  }

  if (!data || data.unavailable) {
    return (
      <ChartEmptyHint subject="L'âge du dernier crawl Googlebot par URL" />
    );
  }

  return (
    <DaysSinceCrawlHistogram
      buckets={data.buckets}
      total={data.total}
      desindexationLink={`/sessions/${sessionId}/neglected/desindexation-risk`}
    />
  );
}

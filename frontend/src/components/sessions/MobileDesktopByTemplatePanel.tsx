"use client";

/**
 * F5-05 — Wrapper du composant Mobile vs Desktop par template.
 */
import { ChartEmptyHint } from "@/components/charts/ChartEmptyHint";
import { MobileDesktopSplitBySegment } from "@/components/charts/MobileDesktopSplitBySegment";
import { Skeleton } from "@/components/ui";
import { useMobileDesktopByTemplate } from "@/hooks/queries/useMobileDesktopByTemplate";
import type { SegmentBackendParams } from "@/lib/segments";

export interface MobileDesktopByTemplatePanelProps {
  sessionId: string;
  segmentParams?: SegmentBackendParams;
}

export function MobileDesktopByTemplatePanel({
  sessionId,
  segmentParams = {},
}: MobileDesktopByTemplatePanelProps) {
  const { data, isLoading } = useMobileDesktopByTemplate(
    sessionId,
    segmentParams,
  );

  if (isLoading) {
    return <Skeleton className="h-[200px] rounded-md" />;
  }
  if (!data || data.unavailable) {
    return <ChartEmptyHint subject="Le split Mobile vs Desktop par template" />;
  }
  return <MobileDesktopSplitBySegment rows={data.templates} />;
}

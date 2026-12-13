"use client";

/**
 * F5-02 — Wrapper Discovery Funnel.
 */
import { ChartEmptyHint } from "@/components/charts/ChartEmptyHint";
import { DiscoveryFunnel } from "@/components/charts/DiscoveryFunnel";
import { Skeleton } from "@/components/ui";
import { useDiscoveryFunnel } from "@/hooks/queries/useDiscoveryFunnel";
import type { SegmentBackendParams } from "@/lib/segments";

export interface DiscoveryFunnelPanelProps {
  sessionId: string;
  segmentParams?: SegmentBackendParams;
}

export function DiscoveryFunnelPanel({
  sessionId,
  segmentParams = {},
}: DiscoveryFunnelPanelProps) {
  const { data, isLoading } = useDiscoveryFunnel(sessionId, segmentParams);

  if (isLoading) {
    return <Skeleton className="h-[280px] rounded-md" />;
  }
  if (!data || data.unavailable) {
    return <ChartEmptyHint subject="L'analyse du funnel de découverte" />;
  }

  const warnings: string[] = [];
  if (data.sitemap_present === false) {
    warnings.push(
      "Sitemap non importé — l'étape 1 ('Dans sitemap') est inactive.",
    );
  }
  if (data.enrich_done === false) {
    warnings.push(
      "Pages non enrichies — les étapes Indexable / Active peuvent être incomplètes.",
    );
  }

  return (
    <DiscoveryFunnel
      stages={data.stages}
      warning={warnings.length > 0 ? warnings.join(" ") : undefined}
    />
  );
}

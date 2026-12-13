"use client";

/**
 * F5-07 — Panel wrapper StatusCodeMatrix.
 *
 * Branché sur la page /sessions/[id] pour repérer les pics 5xx visuellement.
 */
import { useRouter } from "next/navigation";

import { ChartEmptyHint } from "@/components/charts/ChartEmptyHint";
import { StatusCodeMatrix } from "@/components/charts/StatusCodeMatrix";
import { Skeleton } from "@/components/ui";
import { useStatusCodeMatrix } from "@/hooks/queries/useStatusCodeMatrix";
import {
  segmentParamsToSearchParams,
  type SegmentBackendParams,
} from "@/lib/segments";

export interface StatusCodeMatrixPanelProps {
  sessionId: string;
  botFamily?: string;
  segmentParams?: SegmentBackendParams;
}

export function StatusCodeMatrixPanel({
  sessionId,
  botFamily = "googlebot",
  segmentParams = {},
}: StatusCodeMatrixPanelProps) {
  const router = useRouter();
  const { data, isLoading } = useStatusCodeMatrix(sessionId, {
    botFamily,
    segmentParams,
  });

  if (isLoading) {
    return <Skeleton className="h-[200px] rounded-md" />;
  }
  if (!data || data.unavailable) {
    return <ChartEmptyHint subject="La matrice status codes par jour" />;
  }
  return (
    <StatusCodeMatrix
      days={data.days}
      codes={data.codes}
      cells={data.cells}
      onCellClick={(_day, code) => {
        const params = segmentParamsToSearchParams(segmentParams);
        params.set("status_min", code);
        params.set("status_max", code);
        params.set("bot_family", botFamily);
        router.push(`/sessions/${sessionId}/data/audit?${params.toString()}`);
      }}
    />
  );
}

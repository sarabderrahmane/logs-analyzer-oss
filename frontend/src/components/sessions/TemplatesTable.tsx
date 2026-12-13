"use client";

/**
 * T-F-19 — Vue par template (count URLs / hits / waste / TTFB).
 *
 * Click sur la cellule "Template" → drill vers la vue explore filtrée.
 * (Vue /explore prévue en Phase 2 — pour l'instant, la query string est
 * propagée à `/sessions/[id]?template=PDP` pour usage futur.)
 */

import { type ColumnDef } from "@tanstack/react-table";
import Link from "next/link";
import { useMemo } from "react";

import { DataTable, ErrorState, Skeleton } from "@/components/ui";
import { ExportButton } from "@/components/ui/ExportButton";
import { useByTemplate } from "@/hooks/queries/useByTemplate";
import type { paths } from "@/lib/api-client";
import type { SegmentBackendParams } from "@/lib/segments";

type TemplateRow =
  paths["/api/v1/sessions/{session_id}/by-template"]["get"]["responses"]["200"]["content"]["application/json"][number];

export interface TemplatesTableProps {
  sessionId: string;
  segmentParams?: SegmentBackendParams;
}

export function TemplatesTable({
  sessionId,
  segmentParams = {},
}: TemplatesTableProps) {
  const { data, isLoading, error } = useByTemplate(sessionId, {
    params: segmentParams,
  });

  const columns = useMemo<ColumnDef<TemplateRow, unknown>[]>(
    () => [
      {
        accessorKey: "template",
        header: "Template",
        cell: ({ row }) => (
          <Link
            href={`/sessions/${sessionId}?template=${encodeURIComponent(row.original.template)}`}
            className="font-semibold text-cyan underline-offset-4 hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan"
          >
            {row.original.template}
          </Link>
        ),
      },
      {
        accessorKey: "urls",
        header: "URLs",
        cell: ({ row }) => (
          <span className="tabular-nums text-text-2">
            {row.original.urls.toLocaleString("fr-FR")}
          </span>
        ),
      },
      {
        accessorKey: "hits",
        header: "Hits",
        cell: ({ row }) => (
          <span className="tabular-nums text-text">
            {row.original.hits.toLocaleString("fr-FR")}
          </span>
        ),
      },
      {
        accessorKey: "avg_ttfb_ms",
        header: "TTFB moyen",
        cell: ({ row }) => {
          const v = row.original.avg_ttfb_ms;
          if (v == null) return <span className="text-text-5">—</span>;
          const tone =
            v > 1000 ? "text-red" : v > 500 ? "text-amber" : "text-emerald";
          return (
            <span className={`tabular-nums font-semibold ${tone}`}>
              {Math.round(v)} ms
            </span>
          );
        },
      },
    ],
    [sessionId],
  );

  if (error) {
    return <ErrorState title="Impossible de charger la vue par template" />;
  }
  if (isLoading) {
    return <Skeleton className="h-[420px] w-full" />;
  }

  const rows = data ?? [];
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center justify-end">
        <ExportButton
          sessionId={sessionId}
          params={segmentParams}
          rows={rows}
          filenameBase="by-template"
          endpoint="/by-template"
        />
      </div>
      <DataTable
        data={rows}
        columns={columns}
        ariaLabel="Vue par template"
        estimatedRowHeight={40}
        maxHeight={520}
        empty="Aucun template détecté pour cette session."
        initialSorting={[{ id: "hits", desc: true }]}
      />
    </div>
  );
}

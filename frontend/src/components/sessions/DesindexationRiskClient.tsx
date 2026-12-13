"use client";

/**
 * EXT-A — Liste des URLs en risque de désindexation (>130j sans Googlebot).
 */
import type { ColumnDef } from "@tanstack/react-table";
import { useMemo } from "react";

import {
  useDesindexationRisk,
  type DesindexationRiskItem,
} from "@/hooks/queries/useDesindexationRisk";
import { DataTable } from "@/components/ui";

interface Props {
  sessionId: string;
}

export function DesindexationRiskClient({ sessionId }: Props) {
  const { data, isLoading } = useDesindexationRisk(sessionId);

  const columns = useMemo<ColumnDef<DesindexationRiskItem, unknown>[]>(
    () => [
      {
        accessorKey: "url",
        header: "URL",
        size: 360,
        cell: (c) => (
          <span className="font-mono text-[12px] text-text">
            {c.getValue<string>()}
          </span>
        ),
      },
      {
        accessorKey: "days_since",
        header: "Jours sans crawl",
        size: 130,
        cell: (c) => {
          const v = c.getValue<number>();
          return (
            <span
              className={
                v >= 180
                  ? "font-mono text-[12px] font-bold text-red"
                  : "font-mono text-[12px] font-bold text-amber"
              }
            >
              {v}j
            </span>
          );
        },
      },
      {
        accessorKey: "last_seen_googlebot",
        header: "Dernier hit",
        size: 140,
        cell: (c) => (
          <span className="font-mono text-[11px] text-text-3">
            {c.getValue<string | null>() ?? "—"}
          </span>
        ),
      },
      {
        accessorKey: "hits_30d",
        header: "Hits 30j",
        size: 90,
        cell: (c) => {
          const v = c.getValue<number | undefined>();
          return (
            <span className="font-mono text-[11px] text-text-3">
              {v?.toLocaleString("fr-FR") ?? "0"}
            </span>
          );
        },
      },
      {
        accessorKey: "template",
        header: "Template",
        size: 200,
        cell: (c) => (
          <span className="font-mono text-[11px] text-text-3">
            {c.getValue<string | null>() ?? "—"}
          </span>
        ),
      },
    ],
    [],
  );

  if (isLoading) {
    return (
      <p className="text-[12px] italic text-text-3">Chargement…</p>
    );
  }
  if (!data || data.unavailable) {
    return (
      <p className="text-[13px] text-text-3">
        Cette analyse sera disponible dès la livraison Phase 3 backend (T-B-43
        endpoint <code>/desindexation-risk</code>).
      </p>
    );
  }
  if (data.total === 0) {
    return (
      <p className="text-[13px] text-text-3">
        Aucune URL en zone de désindexation. Tous les contenus suivis ont été
        crawlés par Googlebot dans les 130 derniers jours.
      </p>
    );
  }

  const sorted = [...data.items].sort((a, b) => b.days_since - a.days_since);
  return (
    <DataTable
      data={sorted}
      columns={columns}
      estimatedRowHeight={36}
      maxHeight={600}
      ariaLabel="URLs en zone de désindexation"
      persistKey={{ scope: sessionId, tableKey: "desindexation-risk" }}
    />
  );
}

"use client";

/**
 * T-F-49 — Table de deltas par template entre deux sessions.
 */
import { type ColumnDef } from "@tanstack/react-table";
import { useMemo } from "react";

import { DataTable } from "@/components/ui/DataTable";
import type { PerTemplateRow } from "@/hooks/queries/useCompare";

interface Props {
  rows: PerTemplateRow[];
}

export function DeltaTable({ rows }: Props) {
  const columns = useMemo<ColumnDef<PerTemplateRow, unknown>[]>(
    () => [
      {
        id: "template",
        header: "Template",
        accessorKey: "template",
        cell: ({ getValue }) => (
          <span className="font-mono text-[12px] text-text">
            {String(getValue() ?? "")}
          </span>
        ),
      },
      {
        id: "hits_a",
        header: "Hits A",
        accessorKey: "hits_a",
        cell: ({ getValue }) => (
          <span className="font-mono text-[12px] text-text-2">
            {Number(getValue() ?? 0).toLocaleString("fr-FR")}
          </span>
        ),
      },
      {
        id: "hits_b",
        header: "Hits B",
        accessorKey: "hits_b",
        cell: ({ getValue }) => (
          <span className="font-mono text-[12px] text-text-2">
            {Number(getValue() ?? 0).toLocaleString("fr-FR")}
          </span>
        ),
      },
      {
        id: "delta_pct",
        header: "Δ %",
        accessorKey: "delta_pct",
        cell: ({ getValue }) => {
          const v = getValue() as number | null | undefined;
          if (v === null || v === undefined) {
            return <span className="text-text-4">—</span>;
          }
          const cls = v > 0 ? "text-emerald" : v < 0 ? "text-red" : "text-text-2";
          return (
            <span className={`font-mono text-[12px] font-bold ${cls}`}>
              {v > 0 ? "+" : ""}
              {v.toFixed(1)}%
            </span>
          );
        },
      },
    ],
    [],
  );

  return (
    <DataTable
      data={rows}
      columns={columns}
      ariaLabel="Deltas par template"
      initialSorting={[{ id: "delta_pct", desc: false }]}
      empty={
        <p className="px-4 py-8 text-center text-[13px] text-text-3">
          Pas de breakdown par template fourni par le backend.
        </p>
      }
    />
  );
}

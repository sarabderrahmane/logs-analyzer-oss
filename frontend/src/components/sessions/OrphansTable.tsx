"use client";

/**
 * T-F-17 — Tableau virtualisé des URLs orphelines.
 *
 * Une URL orpheline = crawlée par un bot mais absente du sitemap connu /
 * de l'enrichissement CSV. Indique un waste de budget de crawl.
 */

import { type ColumnDef } from "@tanstack/react-table";
import { useMemo, useState } from "react";

import { DataTable, ErrorState, Input, Skeleton } from "@/components/ui";
import { useOrphans } from "@/hooks/queries/useOrphans";
import type { paths } from "@/lib/api-client";

type OrphanRow =
  paths["/api/v1/sessions/{session_id}/orphans"]["get"]["responses"]["200"]["content"]["application/json"][number];

function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toISOString().slice(0, 10);
  } catch {
    return "—";
  }
}

function downloadCsv(rows: OrphanRow[], filename: string) {
  const header = ["url_path", "hits", "first_seen", "last_seen"].join(";");
  const body = rows
    .map((r) =>
      [r.url_path, r.hits, r.first_seen ?? "", r.last_seen ?? ""].join(";"),
    )
    .join("\n");
  const blob = new Blob([`${header}\n${body}`], {
    type: "text/csv;charset=utf-8",
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

export interface OrphansTableProps {
  sessionId: string;
}

export function OrphansTable({ sessionId }: OrphansTableProps) {
  const [filter, setFilter] = useState("");
  const { data, isLoading, error } = useOrphans(sessionId);

  const rows = useMemo<OrphanRow[]>(() => {
    if (!data) return [];
    if (!filter) return data;
    const f = filter.toLowerCase();
    return data.filter((r) => r.url_path.toLowerCase().includes(f));
  }, [data, filter]);

  const columns = useMemo<ColumnDef<OrphanRow, unknown>[]>(
    () => [
      {
        accessorKey: "url_path",
        header: "URL",
        cell: ({ row }) => (
          <span className="font-mono text-[11.5px]">
            {row.original.url_path}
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
        accessorKey: "first_seen",
        header: "Premier vu",
        cell: ({ row }) => (
          <span className="tabular-nums text-text-3">
            {formatDate(row.original.first_seen)}
          </span>
        ),
      },
      {
        accessorKey: "last_seen",
        header: "Dernier vu",
        cell: ({ row }) => (
          <span className="tabular-nums text-text-3">
            {formatDate(row.original.last_seen)}
          </span>
        ),
      },
    ],
    [],
  );

  if (error) {
    return <ErrorState title="Impossible de charger les orphelines" />;
  }

  if (isLoading) {
    return <Skeleton className="h-[420px] w-full" />;
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Input
          type="search"
          placeholder="Filtrer par URL..."
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          aria-label="Filtrer les URLs orphelines"
          className="max-w-sm"
        />
        <div className="flex items-center gap-3">
          <span className="text-[11px] text-text-3">
            {rows.length.toLocaleString("fr-FR")} URLs
          </span>
          <button
            type="button"
            onClick={() => downloadCsv(rows, `orphans-${sessionId}.csv`)}
            className="rounded-md border border-line bg-bg-2 px-3 py-1.5 text-[11px] font-semibold text-text-2 hover:border-text-5 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan"
            disabled={rows.length === 0}
          >
            Export CSV
          </button>
        </div>
      </div>
      <DataTable
        data={rows}
        columns={columns}
        ariaLabel="URLs orphelines"
        estimatedRowHeight={36}
        maxHeight={640}
        empty="Aucune URL orpheline détectée."
        initialSorting={[{ id: "hits", desc: true }]}
      />
    </div>
  );
}

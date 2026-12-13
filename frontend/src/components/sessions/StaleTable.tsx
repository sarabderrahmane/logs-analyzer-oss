"use client";

/**
 * T-F-18 — Tableau virtualisé des URLs `stale`.
 *
 * Une URL stale = présente dans le sitemap / l'enrichissement, non crawlée
 * par Googlebot depuis ≥ N jours. Indique un problème d'indexation /
 * de signalisation.
 */

import { type ColumnDef } from "@tanstack/react-table";
import { useMemo, useState } from "react";

import {
  DataTable,
  ErrorState,
  Input,
  Select,
  Skeleton,
} from "@/components/ui";
import { useStale } from "@/hooks/queries/useStale";
import type { paths } from "@/lib/api-client";

type StaleRow =
  paths["/api/v1/sessions/{session_id}/stale"]["get"]["responses"]["200"]["content"]["application/json"][number];

const PERIOD_OPTIONS = [
  { value: "7", label: "7 jours" },
  { value: "14", label: "14 jours" },
  { value: "30", label: "30 jours" },
  { value: "60", label: "60 jours" },
  { value: "90", label: "90 jours" },
];

function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toISOString().slice(0, 10);
  } catch {
    return "—";
  }
}

function downloadCsv(rows: StaleRow[], filename: string) {
  const header = ["url_path", "template", "total_hits", "last_seen", "days_since"].join(";");
  const body = rows
    .map((r) =>
      [
        r.url_path,
        r.template ?? "",
        r.total_hits,
        r.last_seen ?? "",
        r.days_since,
      ].join(";"),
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

export interface StaleTableProps {
  sessionId: string;
  /** URL Search Console template, e.g. "https://search.google.com/search-console/inspect?resource_id=..." */
  searchConsoleTemplate?: string;
}

export function StaleTable({ sessionId }: StaleTableProps) {
  const [filter, setFilter] = useState("");
  const [minDays, setMinDays] = useState("30");
  const { data, isLoading, error } = useStale(sessionId, {
    min_days: Number(minDays),
  });

  const rows = useMemo<StaleRow[]>(() => {
    if (!data) return [];
    if (!filter) return data;
    const f = filter.toLowerCase();
    return data.filter((r) => r.url_path.toLowerCase().includes(f));
  }, [data, filter]);

  const columns = useMemo<ColumnDef<StaleRow, unknown>[]>(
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
        accessorKey: "template",
        header: "Template",
        cell: ({ row }) => (
          <span className="text-text-3">{row.original.template ?? "—"}</span>
        ),
      },
      {
        accessorKey: "total_hits",
        header: "Total hits",
        cell: ({ row }) => (
          <span className="tabular-nums text-text">
            {row.original.total_hits.toLocaleString("fr-FR")}
          </span>
        ),
      },
      {
        accessorKey: "last_seen",
        header: "Dernière visite",
        cell: ({ row }) => (
          <span className="tabular-nums text-text-3">
            {formatDate(row.original.last_seen)}
          </span>
        ),
      },
      {
        accessorKey: "days_since",
        header: "Jours sans hit",
        cell: ({ row }) => (
          <span className="tabular-nums font-semibold text-amber">
            {row.original.days_since}
          </span>
        ),
      },
    ],
    [],
  );

  if (error) {
    return <ErrorState title="Impossible de charger les URLs stale" />;
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <Select
            value={minDays}
            onChange={(e) => setMinDays(e.target.value)}
            aria-label="Période minimum sans hit"
            className="w-32"
          >
            {PERIOD_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                ≥ {opt.label}
              </option>
            ))}
          </Select>
          <Input
            type="search"
            placeholder="Filtrer par URL..."
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            aria-label="Filtrer les URLs stale"
            className="max-w-sm"
          />
        </div>
        <div className="flex items-center gap-3">
          <span className="text-[11px] text-text-3">
            {rows.length.toLocaleString("fr-FR")} URLs
          </span>
          <button
            type="button"
            onClick={() => downloadCsv(rows, `stale-${sessionId}.csv`)}
            className="rounded-md border border-line bg-bg-2 px-3 py-1.5 text-[11px] font-semibold text-text-2 hover:border-text-5 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan"
            disabled={rows.length === 0}
          >
            Export CSV
          </button>
        </div>
      </div>
      {isLoading ? (
        <Skeleton className="h-[420px] w-full" />
      ) : (
        <DataTable
          data={rows}
          columns={columns}
          ariaLabel="URLs stale"
          estimatedRowHeight={36}
          maxHeight={640}
          empty={`Aucune URL stale ≥ ${minDays} jours.`}
          initialSorting={[{ id: "days_since", desc: true }]}
        />
      )}
    </div>
  );
}

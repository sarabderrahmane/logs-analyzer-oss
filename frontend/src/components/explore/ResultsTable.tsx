"use client";

/**
 * T-F-26 + T-F-32 — Table résultats du workbench Explore.
 *
 * T-F-32 : passage à `useInfiniteTopUrls` (page-based infinite scroll).
 * `data.pages[].items` est aplati ; un sentinel IntersectionObserver
 * en bas de la liste déclenche `fetchNextPage()` quand visible (50 px
 * de marge avant la fin du scroll).
 */

import { useEffect, useMemo, useRef } from "react";
import { type ColumnDef } from "@tanstack/react-table";

import { DataTable } from "@/components/ui";
import { useInfiniteTopUrls } from "@/hooks/queries/useInfiniteTopUrls";

export interface ResultsTableProps {
  sessionId: string;
  params: Record<string, unknown>;
}

interface UrlRow {
  url_path: string;
  hits: number;
  days_crawled: number;
  template?: string | null;
  indexable?: boolean | null;
  last_seen?: string | null;
}

const COLUMNS: ColumnDef<UrlRow>[] = [
  {
    accessorKey: "url_path",
    header: "URL",
    cell: (info) => (
      <span
        className="ui-mono block max-w-[600px] overflow-hidden text-ellipsis whitespace-nowrap text-[12px]"
        title={String(info.getValue() ?? "")}
      >
        {String(info.getValue() ?? "")}
      </span>
    ),
  },
  {
    accessorKey: "hits",
    header: "Hits",
    cell: (info) => (
      <span className="ui-mono text-right text-[12px] font-bold text-text">
        {Number(info.getValue() ?? 0).toLocaleString("fr-FR")}
      </span>
    ),
  },
  {
    accessorKey: "days_crawled",
    header: "Jours/30",
    cell: (info) => (
      <span className="ui-mono text-[11px] text-text-3">
        {Number(info.getValue() ?? 0)}j
      </span>
    ),
  },
  {
    accessorKey: "template",
    header: "Template",
    cell: (info) => (
      <span className="text-[11px] text-text-3">
        {String(info.getValue() ?? "—")}
      </span>
    ),
  },
];

interface PageLike {
  items?: unknown[];
  total?: number;
  has_next?: boolean;
}

export function ResultsTable({ sessionId, params }: ResultsTableProps) {
  const perPage = typeof params.per_page === "number" ? params.per_page : 100;
  const {
    data,
    isLoading,
    isError,
    fetchNextPage,
    hasNextPage,
    isFetchingNextPage,
  } = useInfiniteTopUrls(sessionId, { per_page: perPage });

  const sentinelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const sentinel = sentinelRef.current;
    if (!sentinel) return;
    if (typeof IntersectionObserver === "undefined") return;
    const obs = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting && hasNextPage && !isFetchingNextPage) {
            void fetchNextPage();
          }
        }
      },
      { rootMargin: "50px" },
    );
    obs.observe(sentinel);
    return () => obs.disconnect();
  }, [fetchNextPage, hasNextPage, isFetchingNextPage]);

  const rows = useMemo<UrlRow[]>(() => {
    if (!data) return [];
    const all: UrlRow[] = [];
    for (const page of data.pages as PageLike[]) {
      const items = (page?.items ?? []) as unknown as UrlRow[];
      for (const it of items) all.push(it);
    }
    return all;
  }, [data]);

  const total =
    data && data.pages.length > 0
      ? ((data.pages[0] as PageLike).total ?? rows.length)
      : rows.length;

  if (isLoading) {
    return (
      <div className="flex h-full items-center justify-center text-[13px] text-text-3">
        Chargement…
      </div>
    );
  }
  if (isError) {
    return (
      <div className="flex h-full items-center justify-center text-[13px] text-red">
        Erreur de chargement.
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col gap-2">
      <div className="flex items-baseline justify-between text-[10px] uppercase tracking-[0.12em] text-text-5">
        <span>
          {rows.length.toLocaleString("fr-FR")} / {total.toLocaleString("fr-FR")}
          {" "}lignes chargées
        </span>
        {isFetchingNextPage && <span>Chargement page suivante…</span>}
      </div>
      <DataTable data={rows} columns={COLUMNS} />
      <div
        ref={sentinelRef}
        data-testid="results-sentinel"
        aria-hidden
        className="h-8 w-full"
      />
      {!hasNextPage && rows.length > 0 && (
        <p className="text-center text-[10px] text-text-5">
          Fin des résultats.
        </p>
      )}
    </div>
  );
}

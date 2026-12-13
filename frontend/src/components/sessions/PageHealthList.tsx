"use client";

/**
 * F5-09 — Liste virtualisée Page Health Scores avec pagination.
 *
 * Tri par score ASC par défaut (worst first). Click ligne = drill audit log.
 */

import { useState } from "react";
import Link from "next/link";

import { ChartEmptyHint } from "@/components/charts/ChartEmptyHint";
import { PageHealthScoreBar } from "@/components/charts/PageHealthScoreBar";
import { Button, Skeleton } from "@/components/ui";
import { usePageHealthScores } from "@/hooks/queries/usePageHealthScores";

export interface PageHealthListProps {
  sessionId: string;
  /** Default 50, max 200. */
  perPage?: number;
}

export function PageHealthList({
  sessionId,
  perPage = 50,
}: PageHealthListProps) {
  const [page, setPage] = useState(1);
  const [sort, setSort] = useState<"asc" | "desc">("asc");
  const { data, isLoading } = usePageHealthScores(sessionId, {
    page,
    per_page: perPage,
    sort,
  });

  if (isLoading) {
    return <Skeleton className="h-[400px] rounded-md" />;
  }
  if (!data || data.unavailable) {
    return <ChartEmptyHint subject="Le calcul Page Health Scores" />;
  }

  const totalPages = Math.max(1, Math.ceil(data.total / data.per_page));

  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center justify-between gap-3 text-[12px]">
        <span className="text-text-3">
          {data.total.toLocaleString("fr-FR")} URLs · page {data.page} /{" "}
          {totalPages}
        </span>
        <div className="flex items-center gap-2">
          <span className="text-[10px] uppercase tracking-wider text-text-4">
            Tri
          </span>
          <Button
            variant={sort === "asc" ? "primary" : "subtle"}
            size="sm"
            onClick={() => {
              setSort("asc");
              setPage(1);
            }}
          >
            ↑ Pires d'abord
          </Button>
          <Button
            variant={sort === "desc" ? "primary" : "subtle"}
            size="sm"
            onClick={() => {
              setSort("desc");
              setPage(1);
            }}
          >
            ↓ Meilleures
          </Button>
        </div>
      </div>

      {data.items.length === 0 ? (
        <p className="rounded-md border border-line bg-bg/40 p-6 text-center text-[13px] text-text-3">
          Aucune URL pour cette page.
        </p>
      ) : (
        <table
          className="w-full border-collapse text-left"
          aria-label="Page Health Scores"
        >
          <caption className="sr-only">
            Liste des URLs avec leur score 0-100, raisons, template et
            dernière vue.
          </caption>
          <thead>
            <tr className="border-b border-line text-text-5">
              <th
                scope="col"
                className="py-2 text-[10px] font-bold uppercase tracking-[0.14em]"
              >
                Score
              </th>
              <th
                scope="col"
                className="py-2 text-[10px] font-bold uppercase tracking-[0.14em]"
              >
                URL
              </th>
              <th
                scope="col"
                className="hidden py-2 text-[10px] font-bold uppercase tracking-[0.14em] sm:table-cell"
              >
                Template
              </th>
              <th
                scope="col"
                className="hidden py-2 text-right text-[10px] font-bold uppercase tracking-[0.14em] md:table-cell"
              >
                Dernier hit
              </th>
            </tr>
          </thead>
          <tbody>
            {data.items.map((row, i) => (
              <tr
                key={row.url_path + i}
                className={
                  i < data.items.length - 1 ? "border-b border-line" : undefined
                }
              >
                <td className="w-[260px] py-2">
                  <PageHealthScoreBar
                    score={row.score}
                    reasons={row.reasons}
                  />
                </td>
                <td className="ui-mono max-w-0 overflow-hidden text-ellipsis whitespace-nowrap py-2 pr-3 text-[12px] text-text-2">
                  <span title={row.url_path}>{row.url_path}</span>
                </td>
                <td className="hidden py-2 font-mono text-[11px] text-text-3 sm:table-cell">
                  {row.template ?? "—"}
                </td>
                <td className="hidden py-2 text-right font-mono text-[11px] text-text-4 md:table-cell">
                  {row.last_seen
                    ? new Date(row.last_seen).toLocaleDateString("fr-FR", {
                        day: "2-digit",
                        month: "short",
                      })
                    : "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {totalPages > 1 && (
        <nav
          className="flex items-center justify-between gap-3"
          aria-label="Pagination"
        >
          <Button
            variant="subtle"
            size="sm"
            disabled={page === 1}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
          >
            ← Précédent
          </Button>
          <span className="font-mono text-[11px] text-text-4">
            {data.page} / {totalPages}
          </span>
          <Button
            variant="subtle"
            size="sm"
            disabled={page >= totalPages}
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
          >
            Suivant →
          </Button>
        </nav>
      )}

      <div>
        <Link
          href={`/sessions/${sessionId}/neglected/desindexation-risk`}
          className="text-[11px] text-blue underline-offset-2 hover:underline"
        >
          Voir aussi : pages en zone de désindexation (130j) →
        </Link>
      </div>
    </div>
  );
}

"use client";

/**
 * EXT-B — GEO/AEO Score : visibilité dans les LLM (chatgpt, perplexity,
 * claude, oai-searchbot...).
 */
import type { ColumnDef } from "@tanstack/react-table";
import { useMemo } from "react";

import { DataTable } from "@/components/ui";
import {
  useGeoScore,
  type GeoTopUrl,
} from "@/hooks/queries/useGeoScore";

interface Props {
  sessionId: string;
}

function ScoreDonut({ score }: { score: number }) {
  const size = 220;
  const r = size / 2 - 14;
  const c = 2 * Math.PI * r;
  const off = c * (1 - Math.max(0, Math.min(100, score)) / 100);
  const grade =
    score >= 75 ? "Excellent" : score >= 50 ? "Bon" : score >= 25 ? "Moyen" : "Faible";
  const color =
    score >= 75 ? "#10B981" : score >= 50 ? "#84CC16" : score >= 25 ? "#F59E0B" : "#EF4444";
  return (
    <svg width={size} height={size} role="img" aria-label={`Score GEO ${score}/100`}>
      <circle
        cx={size / 2}
        cy={size / 2}
        r={r}
        fill="none"
        stroke="#EEF2F6"
        strokeWidth={14}
      />
      <circle
        cx={size / 2}
        cy={size / 2}
        r={r}
        fill="none"
        stroke={color}
        strokeWidth={14}
        strokeLinecap="round"
        strokeDasharray={c}
        strokeDashoffset={off}
        transform={`rotate(-90 ${size / 2} ${size / 2})`}
      />
      <text
        x={size / 2}
        y={size / 2 - 4}
        textAnchor="middle"
        fontSize="48"
        fontWeight="700"
        fill="#F1F5F9"
        fontFamily="ui-monospace,monospace"
      >
        {Math.round(score)}
      </text>
      <text
        x={size / 2}
        y={size / 2 + 22}
        textAnchor="middle"
        fontSize="11"
        fill="#94A3B8"
      >
        / 100 · {grade}
      </text>
    </svg>
  );
}

export function GeoScoreClient({ sessionId }: Props) {
  const { data, isLoading } = useGeoScore(sessionId);

  const columns = useMemo<ColumnDef<GeoTopUrl, unknown>[]>(
    () => [
      {
        accessorKey: "url",
        header: "URL",
        size: 400,
        cell: (c) => (
          <span className="font-mono text-[12px] text-text">
            {c.getValue<string>()}
          </span>
        ),
      },
      {
        accessorKey: "total_llm_hits",
        header: "Hits LLM total",
        size: 130,
        cell: (c) => (
          <span className="font-mono text-[12px] font-bold text-emerald">
            {c.getValue<number>().toLocaleString("fr-FR")}
          </span>
        ),
      },
      {
        id: "by_bot_summary",
        header: "Top bot",
        size: 200,
        cell: (c) => {
          const by = c.row.original.by_bot;
          const top = Object.entries(by).sort((a, b) => b[1] - a[1])[0];
          if (!top) return <span className="text-text-4">—</span>;
          return (
            <span className="font-mono text-[11px] text-text-2">
              {top[0]} · {top[1].toLocaleString("fr-FR")}
            </span>
          );
        },
      },
    ],
    [],
  );

  if (isLoading) {
    return <p className="text-[12px] italic text-text-3">Chargement…</p>;
  }
  if (!data || data.unavailable) {
    return (
      <div className="rounded-md border border-line bg-bg-2 p-5">
        <p className="text-[13px] text-text-3">
          Cette analyse sera disponible dès la livraison Phase 3 backend
          (endpoint <code>/geo-score</code> consolidant les hits IA bots :
          chatgpt-user, oai-searchbot, claude-web, perplexity-user).
        </p>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-[260px_1fr]">
        <div className="flex items-center justify-center rounded-md border border-line bg-bg-2 p-4">
          <ScoreDonut score={data.score} />
        </div>
        <div className="rounded-md border border-line bg-bg-2 p-4">
          <div className="text-[11px] font-semibold uppercase tracking-[0.14em] text-text-5">
            Breakdown par bot IA
          </div>
          {data.breakdown.length === 0 ? (
            <p className="mt-3 text-[12px] text-text-3">
              Aucun bot IA détecté sur cette session.
            </p>
          ) : (
            <ul className="mt-3 grid grid-cols-2 gap-3">
              {data.breakdown.map((b) => (
                <li
                  key={b.bot}
                  className="rounded border border-line bg-bg-3 p-3"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-[12px] font-bold text-text">
                      {b.bot}
                    </span>
                    <span className="font-mono text-[14px] font-bold text-emerald">
                      {Math.round(b.score)}
                    </span>
                  </div>
                  <div className="mt-1 text-[10px] text-text-4">
                    {b.hits.toLocaleString("fr-FR")} hits ·{" "}
                    {b.unique_urls.toLocaleString("fr-FR")} URLs uniques
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      <div>
        <div className="mb-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-text-5">
          Top URLs vues par les LLM
        </div>
        {data.top_urls.length === 0 ? (
          <p className="text-[12px] text-text-3">
            Aucune URL vue par un LLM sur cette session.
          </p>
        ) : (
          <DataTable
            data={data.top_urls}
            columns={columns}
            estimatedRowHeight={36}
            maxHeight={500}
            ariaLabel="Top URLs vues par les LLM"
            persistKey={{ scope: sessionId, tableKey: "geo-top-urls" }}
          />
        )}
      </div>
    </div>
  );
}

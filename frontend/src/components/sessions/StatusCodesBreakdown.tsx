"use client";

/**
 * T-F-22 — Distribution des status codes (donut + breakdown).
 *
 * L'API retourne `{ "200": 1234, "301": 12, ... }`. On groupe par classe
 * (2xx/3xx/4xx/5xx) avec drill-down par code dans la liste.
 */

import { useMemo } from "react";

import { StatusDonut } from "@/components/charts/StatusDonut";
import { ErrorState, Skeleton } from "@/components/ui";
import { cn } from "@/lib/cn";
import { useStatusCodes } from "@/hooks/queries/useStatusCodes";
import type { SegmentBackendParams } from "@/lib/segments";

type Bucket = "2xx" | "3xx" | "4xx" | "5xx" | "other";

const BUCKET_TONE: Record<
  Bucket,
  { label: string; bg: string; text: string }
> = {
  "2xx": { label: "Succès", bg: "bg-emerald", text: "text-emerald" },
  "3xx": { label: "Redirections", bg: "bg-cyan", text: "text-cyan" },
  "4xx": { label: "Erreurs client", bg: "bg-amber", text: "text-amber" },
  "5xx": { label: "Erreurs serveur", bg: "bg-red", text: "text-red" },
  other: { label: "Autre", bg: "bg-text-5", text: "text-text-5" },
};

function bucketOf(code: string): Bucket {
  const n = Number(code);
  if (n >= 200 && n < 300) return "2xx";
  if (n >= 300 && n < 400) return "3xx";
  if (n >= 400 && n < 500) return "4xx";
  if (n >= 500 && n < 600) return "5xx";
  return "other";
}

export interface StatusCodesBreakdownProps {
  sessionId: string;
  segmentParams?: SegmentBackendParams;
}

export function StatusCodesBreakdown({
  sessionId,
  segmentParams = {},
}: StatusCodesBreakdownProps) {
  const { data, isLoading, error } = useStatusCodes(sessionId, segmentParams);

  const aggregated = useMemo(() => {
    if (!data) return null;
    const total = Object.values(data).reduce<number>((acc, n) => acc + n, 0);
    const byBucket: Record<Bucket, { count: number; codes: [string, number][] }> = {
      "2xx": { count: 0, codes: [] },
      "3xx": { count: 0, codes: [] },
      "4xx": { count: 0, codes: [] },
      "5xx": { count: 0, codes: [] },
      other: { count: 0, codes: [] },
    };
    for (const [code, count] of Object.entries(data)) {
      const b = bucketOf(code);
      byBucket[b].count += count;
      byBucket[b].codes.push([code, count]);
    }
    for (const k of Object.keys(byBucket) as Bucket[]) {
      byBucket[k].codes.sort((a, b) => b[1] - a[1]);
    }
    return { total, byBucket };
  }, [data]);

  if (error) {
    return <ErrorState title="Impossible de charger la distribution" />;
  }
  if (isLoading || !aggregated) {
    return <Skeleton className="h-[200px] w-full" />;
  }
  if (aggregated.total === 0) {
    return (
      <p className="rounded-md border border-line bg-bg-2 p-4 text-center text-[12px] text-text-3">
        Aucun status code enregistré.
      </p>
    );
  }

  const buckets: Bucket[] = ["2xx", "3xx", "4xx", "5xx"];

  // Donut chart (StatusDonut). Le breakdown detail attendu par le composant
  // est { 200: count, 301: count, ... } — c'est exactement le format que
  // l'API renvoie (Record<string, number>), il faut juste convertir les cles
  // string en number.
  const donutBuckets = {
    "2xx": aggregated.byBucket["2xx"].count,
    "3xx": aggregated.byBucket["3xx"].count,
    "4xx": aggregated.byBucket["4xx"].count,
    "5xx": aggregated.byBucket["5xx"].count,
    detail: data
      ? Object.fromEntries(
          Object.entries(data).map(([k, v]) => [Number(k), v]),
        )
      : undefined,
  };

  return (
    <div className="flex flex-col gap-5">
      {/* Donut SVG + bar stacked compagnon */}
      <div className="grid grid-cols-1 items-center gap-5 md:grid-cols-[260px_1fr]">
        <div className="flex justify-center">
          <StatusDonut width={260} height={260} buckets={donutBuckets} />
        </div>
        <div
          role="img"
          aria-label="Répartition des status codes par classe"
          className="flex h-3 w-full overflow-hidden rounded-md border border-line md:hidden"
        >
          {buckets.map((b) => {
            const pct = (aggregated.byBucket[b].count / aggregated.total) * 100;
            if (pct < 0.1) return null;
            return (
              <span
                key={b}
                className={cn(BUCKET_TONE[b].bg, "block h-full")}
                style={{ width: `${pct}%` }}
                title={`${BUCKET_TONE[b].label} — ${pct.toFixed(1)}%`}
              />
            );
          })}
        </div>

      </div>
      {/* Legend / drill */}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {buckets.map((b) => {
          const pct = (aggregated.byBucket[b].count / aggregated.total) * 100;
          return (
            <div
              key={b}
              className="rounded-md border border-line bg-bg-2 p-3"
            >
              <div className="flex items-center gap-2">
                <span
                  aria-hidden
                  className={cn("h-2 w-2 rounded-full", BUCKET_TONE[b].bg)}
                />
                <span className="text-[10px] font-bold uppercase tracking-[0.14em] text-text-5">
                  {b}
                </span>
              </div>
              <div className="mt-1.5 text-[20px] font-bold tabular-nums text-text">
                {aggregated.byBucket[b].count.toLocaleString("fr-FR")}
              </div>
              <div className={cn("text-[11px] tabular-nums", BUCKET_TONE[b].text)}>
                {pct.toFixed(1)}%
              </div>
              {aggregated.byBucket[b].codes.length > 0 && (
                <ul className="mt-2 flex flex-wrap gap-1.5">
                  {aggregated.byBucket[b].codes.slice(0, 4).map(([code, n]) => (
                    <li
                      key={code}
                      className="rounded-sm border border-line bg-bg-3 px-1.5 py-0.5 font-mono text-[10px] tabular-nums text-text-2"
                      title={`${code} — ${n.toLocaleString("fr-FR")} hits`}
                    >
                      {code}{" "}
                      <span className="text-text-5">
                        {n.toLocaleString("fr-FR")}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

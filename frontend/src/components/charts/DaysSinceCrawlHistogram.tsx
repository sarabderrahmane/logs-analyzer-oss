"use client";

/**
 * F5-04 — Histogramme distribution âge dernier crawl Googlebot.
 *
 * Visualise combien d'URLs ont été crawlées il y a 0/1-7/8-30/31-60/61-130/>130
 * jours. Le bucket >130j est coloré en rouge (zone de risque désindexation,
 * cf. règle des 130 jours documentée dans le brief Botify).
 */

import Link from "next/link";

import { cn } from "@/lib/cn";
import type { DaysSinceCrawlBucket } from "@/hooks/queries/useDaysSinceCrawlHistogram";

export interface DaysSinceCrawlHistogramProps {
  buckets: DaysSinceCrawlBucket[];
  total: number;
  /** Lien optionnel vers la page /desindexation-risk pour drill-down. */
  desindexationLink?: string;
  /** Hauteur barre en px (default 28). */
  barHeight?: number;
  /** Désactive l'animation pour les tests. */
  animate?: boolean;
}

const SAFE_COLOR = "#10B981";
const WARN_COLOR = "#F59E0B";
const DANGER_COLOR = "#EF4444";

function colorFor(bucket: DaysSinceCrawlBucket, index: number): string {
  if (bucket.danger) return DANGER_COLOR;
  // Gradient implicite vert → orange selon âge
  if (index <= 1) return SAFE_COLOR;
  if (index <= 3) return "#84CC16";
  return WARN_COLOR;
}

export function DaysSinceCrawlHistogram({
  buckets,
  total,
  desindexationLink,
  barHeight = 28,
  animate = true,
}: DaysSinceCrawlHistogramProps) {
  const max = Math.max(1, ...buckets.map((b) => b.count));
  const dangerBucket = buckets.find((b) => b.danger);
  const dangerCount = dangerBucket?.count ?? 0;
  const dangerPct = total > 0 ? (dangerCount / total) * 100 : 0;

  if (total === 0) {
    return (
      <div
        role="status"
        className="flex items-center justify-center rounded-md border border-line bg-bg/40 p-6 text-[13px] text-text-3"
      >
        Pas encore de données pour calculer l'âge du dernier crawl.
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-3">
      <table
        className="w-full border-collapse"
        aria-label="Distribution âge dernier crawl Googlebot"
      >
        <caption className="sr-only">
          Histogramme du nombre d'URLs par bucket d'âge depuis le dernier hit
          Googlebot. Total {total.toLocaleString("fr-FR")} URLs.
        </caption>
        <thead className="sr-only">
          <tr>
            <th>Bucket</th>
            <th>URLs</th>
            <th>Pourcentage</th>
          </tr>
        </thead>
        <tbody>
          {buckets.map((b, i) => {
            const pct = (b.count / max) * 100;
            const totalPct = total > 0 ? (b.count / total) * 100 : 0;
            return (
              <tr key={b.label} className="align-middle">
                <td className="w-[140px] py-1.5 pr-3 text-[12px] font-semibold text-text-2">
                  {b.label}
                  {b.danger && (
                    <span className="ml-1 text-[10px] font-bold uppercase tracking-[0.1em] text-red">
                      risque
                    </span>
                  )}
                </td>
                <td className="py-1.5">
                  <div
                    className="relative h-full overflow-hidden rounded-sm bg-bg-3"
                    style={{ height: barHeight }}
                  >
                    <div
                      className={cn(
                        "h-full",
                        animate && "transition-[width] duration-700 ease-out",
                      )}
                      style={{
                        width: `${pct}%`,
                        background: colorFor(b, i),
                        boxShadow: `inset 0 1px 0 ${colorFor(b, i)}66`,
                      }}
                    />
                    <span className="absolute right-2 top-1/2 -translate-y-1/2 font-mono text-[11px] font-bold text-white">
                      {b.count.toLocaleString("fr-FR")}
                    </span>
                  </div>
                </td>
                <td className="w-[60px] py-1.5 pl-3 text-right font-mono text-[11px] text-text-3 tabular-nums">
                  {totalPct.toFixed(1)}%
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>

      {dangerCount > 0 && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-md border-l-2 border-red bg-red/10 px-4 py-3"
        >
          <div>
            <div className="text-[10px] font-bold uppercase tracking-[0.14em] text-red">
              Règle des 130 jours
            </div>
            <p className="m-0 mt-1 text-[13px] text-text-2">
              <b className="text-red">
                {dangerCount.toLocaleString("fr-FR")} URLs
              </b>{" "}
              ({dangerPct.toFixed(1)}%) n'ont pas été crawlées par Googlebot
              depuis plus de 130 jours — risque de désindexation.
            </p>
          </div>
          {desindexationLink && (
            <Link
              href={desindexationLink}
              className="text-[12px] font-semibold text-red underline-offset-2 hover:underline"
            >
              Voir la liste →
            </Link>
          )}
        </div>
      )}
    </div>
  );
}

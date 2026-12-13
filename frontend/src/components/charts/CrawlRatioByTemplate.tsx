"use client";

/**
 * F5-03 — Stacked horizontal bar par template : URLs crawlées vs non
 * crawlées. Ratio coloré (rouge si ratio < 30%, amber 30-60%, vert >60%).
 * Tri par ratio ASC : les templates "abandonnés" remontent en haut.
 */

import type { CrawlRatioRow } from "@/hooks/queries/useCrawlRatioByTemplate";

export interface CrawlRatioByTemplateProps {
  rows: CrawlRatioRow[];
  /** Click une ligne = drill template detail. */
  onTemplateClick?: (template: string) => void;
  barHeight?: number;
  animate?: boolean;
}

const NOT_CRAWLED_COLOR = "#6E7E94";

function ratioColor(ratio: number): string {
  if (ratio < 0.3) return "#EF4444";
  if (ratio < 0.6) return "#F59E0B";
  return "#10B981";
}

export function CrawlRatioByTemplate({
  rows,
  onTemplateClick,
  barHeight = 26,
  animate = true,
}: CrawlRatioByTemplateProps) {
  const sorted = [...rows].sort(
    (a, b) => a.ratio_crawled - b.ratio_crawled,
  );

  if (sorted.length === 0) {
    return (
      <div
        role="status"
        className="rounded-md border border-line bg-bg/40 p-6 text-center text-[13px] text-text-3"
      >
        Pas encore de données crawl-ratio par template (nécessite enrichissement
        des pages).
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center gap-3 text-[11px] text-text-3">
        <span className="inline-flex items-center gap-1.5">
          <span
            aria-hidden
            className="inline-block h-2.5 w-2.5 rounded-sm"
            style={{ background: "#10B981" }}
          />
          Crawlées (≥60%)
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span
            aria-hidden
            className="inline-block h-2.5 w-2.5 rounded-sm"
            style={{ background: "#F59E0B" }}
          />
          Partielles (30-60%)
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span
            aria-hidden
            className="inline-block h-2.5 w-2.5 rounded-sm"
            style={{ background: "#EF4444" }}
          />
          Abandonnées (&lt;30%)
        </span>
      </div>

      <table
        className="w-full border-collapse"
        aria-label="Ratio crawl par template"
      >
        <caption className="sr-only">
          Pour chaque template : nombre d'URLs connues, crawlées par
          Googlebot, ratio.
        </caption>
        <thead className="sr-only">
          <tr>
            <th>Template</th>
            <th>URLs crawlées / total</th>
            <th>Ratio</th>
          </tr>
        </thead>
        <tbody>
          {sorted.map((r) => {
            const pct = Math.max(0, Math.min(100, r.ratio_crawled * 100));
            const color = ratioColor(r.ratio_crawled);
            const Wrapper = onTemplateClick ? "button" : "div";
            return (
              <tr key={r.template} className="align-middle">
                <td colSpan={3} className="py-1">
                  <Wrapper
                    className={
                      "block w-full text-left " +
                      (onTemplateClick
                        ? "cursor-pointer rounded-sm hover:bg-bg-3 focus-visible:bg-bg-3 focus-visible:outline-none"
                        : "")
                    }
                    onClick={
                      onTemplateClick
                        ? () => onTemplateClick(r.template)
                        : undefined
                    }
                  >
                    <div className="flex items-center gap-3 px-2 py-1">
                      <div className="w-[180px] truncate font-mono text-[12px] text-text-2">
                        <span title={r.template}>{r.template}</span>
                      </div>
                      <div
                        className="relative flex flex-1 overflow-hidden rounded-sm bg-bg-3"
                        style={{ height: barHeight }}
                      >
                        <div
                          aria-hidden
                          style={{
                            width: `${pct}%`,
                            background: color,
                            transition: animate
                              ? "width .7s ease-out"
                              : undefined,
                          }}
                        />
                        <div
                          aria-hidden
                          style={{
                            width: `${100 - pct}%`,
                            background: NOT_CRAWLED_COLOR,
                            transition: animate
                              ? "width .7s ease-out"
                              : undefined,
                          }}
                        />
                        <span className="absolute inset-0 flex items-center justify-center font-mono text-[11px] font-bold text-white drop-shadow">
                          {pct.toFixed(1)}%
                        </span>
                      </div>
                      <div className="w-[160px] text-right font-mono text-[11px] text-text-3 tabular-nums">
                        {r.urls_crawled.toLocaleString("fr-FR")} /{" "}
                        {r.total_urls_known.toLocaleString("fr-FR")} URLs
                        <div className="text-[10px] text-text-4">
                          {r.hits_googlebot.toLocaleString("fr-FR")} hits
                        </div>
                      </div>
                    </div>
                  </Wrapper>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

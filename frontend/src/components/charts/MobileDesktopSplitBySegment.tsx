"use client";

/**
 * F5-05 — Stacked bar mobile vs desktop par template.
 *
 * Identifie immédiatement les templates encore crawlés majoritairement
 * Desktop (mauvais signe Mobile-First Indexing). Tri par mobile_pct ASC
 * pour faire apparaître les pires en haut.
 */

import { cn } from "@/lib/cn";
import type { MobileDesktopByTemplateRow } from "@/hooks/queries/useMobileDesktopByTemplate";

export interface MobileDesktopSplitBySegmentProps {
  rows: MobileDesktopByTemplateRow[];
  /** Hauteur de chaque barre (px). Default 24. */
  barHeight?: number;
  /** Désactiver l'animation pour les tests. */
  animate?: boolean;
}

const MOBILE_COLOR = "#3B82F6";
const DESKTOP_COLOR = "#A855F7";

export function MobileDesktopSplitBySegment({
  rows,
  barHeight = 24,
  animate = true,
}: MobileDesktopSplitBySegmentProps) {
  const sorted = [...rows].sort((a, b) => a.mobile_pct - b.mobile_pct);

  if (sorted.length === 0) {
    return (
      <div
        role="status"
        className="rounded-md border border-line bg-bg/40 p-6 text-center text-[13px] text-text-3"
      >
        Pas encore de données mobile / desktop par template.
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center gap-4 text-[11px] text-text-3">
        <span className="inline-flex items-center gap-1.5">
          <span
            aria-hidden
            className="inline-block h-2.5 w-2.5 rounded-sm"
            style={{ background: MOBILE_COLOR }}
          />
          Mobile
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span
            aria-hidden
            className="inline-block h-2.5 w-2.5 rounded-sm"
            style={{ background: DESKTOP_COLOR }}
          />
          Desktop
        </span>
        <span className="ml-auto text-text-4">
          Tri : pires templates en haut (Mobile %)
        </span>
      </div>

      <table
        className="w-full border-collapse"
        aria-label="Répartition Mobile vs Desktop par template"
      >
        <caption className="sr-only">
          Pour chaque template, ratio Googlebot Smartphone vs Desktop. Les
          templates où Desktop &gt; 50% sont marqués comme avertissement.
        </caption>
        <thead className="sr-only">
          <tr>
            <th>Template</th>
            <th>Mobile</th>
            <th>Desktop</th>
            <th>Total hits</th>
          </tr>
        </thead>
        <tbody>
          {sorted.map((r) => {
            const mobilePct = Math.max(0, Math.min(100, r.mobile_pct));
            return (
              <tr key={r.template} className="align-middle">
                <td className="w-[180px] truncate py-1.5 pr-3 font-mono text-[12px] text-text-2">
                  <span title={r.template}>{r.template}</span>
                  {r.warning && (
                    <span className="ml-1 align-middle text-[10px] font-bold uppercase tracking-[0.1em] text-amber">
                      ⚠ desktop-heavy
                    </span>
                  )}
                </td>
                <td className="py-1.5">
                  <div
                    className={cn(
                      "flex overflow-hidden rounded-sm bg-bg-3",
                      r.warning && "ring-1 ring-amber/40",
                    )}
                    style={{ height: barHeight }}
                  >
                    <div
                      style={{
                        width: `${mobilePct}%`,
                        background: MOBILE_COLOR,
                        transition: animate ? "width .7s ease-out" : undefined,
                      }}
                      aria-hidden
                    />
                    <div
                      style={{
                        width: `${100 - mobilePct}%`,
                        background: DESKTOP_COLOR,
                        transition: animate ? "width .7s ease-out" : undefined,
                      }}
                      aria-hidden
                    />
                  </div>
                </td>
                <td className="w-[120px] py-1.5 pl-3 text-right font-mono text-[11px] text-text-3 tabular-nums">
                  <div>
                    <span className="text-blue">{mobilePct.toFixed(0)}%</span>
                    {" / "}
                    <span className="text-violet">
                      {(100 - mobilePct).toFixed(0)}%
                    </span>
                  </div>
                  <div className="text-[10px] text-text-4">
                    {r.total.toLocaleString("fr-FR")} hits
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

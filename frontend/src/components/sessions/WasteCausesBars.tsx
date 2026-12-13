"use client";

/**
 * Synthèse gaspillage — barres par cause, interactives (survol → tooltip
 * hits + part exacte, standard marché).
 */

import { useState } from "react";

import { HoverTipBox } from "@/components/charts/HoverTipBox";

export interface WasteCause {
  key: string;
  label: string;
  hits: number;
  pct: number;
  color: string;
}

export function WasteCausesBars({ causes }: { causes: WasteCause[] }) {
  const [hover, setHover] = useState<string | null>(null);
  const maxPct = Math.max(...causes.map((c) => c.pct), 1);

  return (
    <div className="flex flex-col gap-[9px]">
      {causes.map((c) => {
        const active = hover === c.key;
        return (
          <div
            key={c.key}
            onMouseEnter={() => setHover(c.key)}
            onMouseLeave={() => setHover(null)}
            className="relative grid grid-cols-[150px_minmax(0,1fr)_90px] items-center gap-3 rounded-[6px] px-1 py-0.5 transition hover:bg-[#F6F8FB]"
          >
            <div className="text-[12.5px] font-medium text-text-2">{c.label}</div>
            <div className="h-3.5 overflow-hidden rounded bg-[#F1F4F8]">
              <div
                className="h-full rounded transition-[filter]"
                style={{
                  width: `${Math.max(1, (c.pct / maxPct) * 100)}%`,
                  background: c.color,
                  filter: active ? "brightness(1.1)" : undefined,
                }}
              />
            </div>
            <div className="ui-mono text-right text-[12px] text-text">
              {new Intl.NumberFormat("fr-FR", {
                notation: "compact",
                maximumFractionDigits: 2,
              }).format(c.hits)}{" "}
              · {Math.round(c.pct)} %
            </div>
            {active && (
              <HoverTipBox x={180} y={2}>
                <span className="text-text-3">{c.label}</span>{" "}
                <span className="ui-mono font-semibold text-text">
                  {c.hits.toLocaleString("fr-FR")} hits ·{" "}
                  {c.pct.toFixed(1).replace(".", ",")} % du crawl
                </span>
              </HoverTipBox>
            )}
          </div>
        );
      })}
    </div>
  );
}

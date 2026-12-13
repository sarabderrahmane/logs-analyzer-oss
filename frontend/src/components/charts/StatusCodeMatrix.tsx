"use client";

/**
 * F5-07 — Heatmap matrice (jour × code HTTP).
 *
 * Affichage compact pour repérer instantanément les pics 5xx, les vagues
 * 404, etc. La couleur est gradient bleu→rouge selon code (2xx vert, 3xx
 * amber, 4xx orange, 5xx rouge), saturation = volume.
 */

import { useMemo, useState } from "react";

import { cn } from "@/lib/cn";
import { statusColor } from "@/lib/charts/colors";

export interface StatusCodeMatrixProps {
  days: string[];
  codes: string[];
  cells: { day: string; code: string; count: number }[];
  /** Cell size in px. Default 22. */
  cellSize?: number;
  /** Click handler — ex: drill /sample-hits?day=&status=. */
  onCellClick?: (day: string, code: string, count: number) => void;
}

interface CellPos {
  day: string;
  code: string;
  count: number;
}

function lerpAlpha(value: number, max: number): number {
  if (max <= 0) return 0;
  const ratio = Math.min(1, value / max);
  // Echelle log-like pour mieux distinguer les petits volumes
  return 0.15 + 0.85 * Math.sqrt(ratio);
}

export function StatusCodeMatrix({
  days,
  codes,
  cells,
  cellSize = 22,
  onCellClick,
}: StatusCodeMatrixProps) {
  const [hover, setHover] = useState<CellPos | null>(null);

  const lookup = useMemo(() => {
    const m = new Map<string, number>();
    let max = 0;
    for (const c of cells) {
      m.set(`${c.day}|${c.code}`, c.count);
      if (c.count > max) max = c.count;
    }
    return { map: m, max };
  }, [cells]);

  if (days.length === 0 || codes.length === 0) {
    return (
      <div
        role="status"
        className="rounded-md border border-line bg-bg/40 p-6 text-center text-[13px] text-text-3"
      >
        Pas encore de données pour la matrice status codes.
      </div>
    );
  }

  const labelColWidth = 56;

  return (
    <div className="relative flex flex-col gap-2">
      {/* UI-pass 2026-05-04 (audit Agent C) : color-legend pour la
          saturation = volume. Datadog/Grafana pattern. */}
      <ColorLegend max={lookup.max} />
      <div className="overflow-x-auto">
        <table
          className="border-collapse"
          aria-label="Matrice jour × code HTTP"
        >
          <caption className="sr-only">
            Heatmap intensité par cellule = volume de hits ce jour-là pour ce
            code HTTP. Cliquer sur une cellule pour drilldown.
          </caption>
          <thead>
            <tr>
              <th
                style={{ width: labelColWidth }}
                className="sticky left-0 z-10 bg-bg-2 text-[10px] font-bold uppercase tracking-[0.14em] text-text-5"
              >
                Jour
              </th>
              {codes.map((code) => (
                <th
                  key={code}
                  scope="col"
                  className="px-1 py-1 font-mono text-[11px] font-bold text-text-3"
                  style={{ width: cellSize, minWidth: cellSize }}
                >
                  {code}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {days.map((day) => (
              <tr key={day}>
                <th
                  scope="row"
                  style={{ width: labelColWidth }}
                  className="sticky left-0 z-10 bg-bg-2 px-1 py-0.5 text-right font-mono text-[10px] text-text-4"
                >
                  {day.slice(5) /* MM-DD */}
                </th>
                {codes.map((code) => {
                  const count = lookup.map.get(`${day}|${code}`) ?? 0;
                  const base = statusColor(parseInt(code, 10) || 200);
                  const alpha = lerpAlpha(count, lookup.max);
                  const cellId = `${day}|${code}`;
                  const isHover =
                    hover?.day === day && hover.code === code;
                  return (
                    <td
                      key={cellId}
                      style={{
                        width: cellSize,
                        height: cellSize,
                        background:
                          count > 0
                            ? `${base}${Math.round(alpha * 255)
                                .toString(16)
                                .padStart(2, "0")}`
                            : "transparent",
                        boxShadow: isHover
                          ? `inset 0 0 0 1.5px ${base}`
                          : undefined,
                      }}
                      className={cn(
                        "border border-bg-3/50 text-center align-middle",
                        count > 0 && onCellClick && "cursor-pointer",
                      )}
                      onMouseEnter={() =>
                        setHover({ day, code, count })
                      }
                      onMouseLeave={() => setHover(null)}
                      onClick={() => {
                        if (count > 0 && onCellClick) {
                          onCellClick(day, code, count);
                        }
                      }}
                      title={`${day} · ${code} · ${count.toLocaleString("fr-FR")} hits`}
                    >
                      <span className="sr-only">
                        {day} {code}: {count} hits
                      </span>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {hover && (
        <div
          aria-live="polite"
          className="rounded-md border border-line bg-bg-3 px-3 py-2 text-[12px]"
        >
          <span className="font-mono text-text-3">{hover.day}</span> ·{" "}
          <span className="font-bold text-text">code {hover.code}</span> :{" "}
          <span className="font-mono font-bold text-text">
            {hover.count.toLocaleString("fr-FR")} hits
          </span>
        </div>
      )}
    </div>
  );
}

/**
 * Color legend : strip horizontal montrant la saturation min→max.
 * Reutilisable par les autres heatmaps de l'app (BotByTemplate, CrawlHeatmap)
 * apres extraction si le besoin se confirme.
 */
function ColorLegend({ max }: { max: number }) {
  if (max <= 0) return null;
  // Sample 20 alphas le long de l'echelle pour generer un degrade lisse.
  const stops = Array.from({ length: 20 }, (_, i) => i / 19);
  const baseColor = "#3B82F6"; // bleu de reference
  return (
    <div className="flex items-center gap-2 self-start text-[10px] text-text-4">
      <span className="font-mono">0</span>
      <div
        aria-hidden
        className="flex h-2 w-[140px] overflow-hidden rounded-sm border border-line"
      >
        {stops.map((s) => {
          const alpha = lerpAlpha(s * max, max);
          return (
            <span
              key={s}
              className="block h-full flex-1"
              style={{
                background: `${baseColor}${Math.round(alpha * 255)
                  .toString(16)
                  .padStart(2, "0")}`,
              }}
            />
          );
        })}
      </div>
      <span className="font-mono">{max.toLocaleString("fr-FR")}</span>
      <span className="ml-1 italic">hits / cellule</span>
    </div>
  );
}

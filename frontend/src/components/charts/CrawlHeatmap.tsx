"use client";

/**
 * T-F-36 — Heatmap URL × jour.
 *
 * Rendu SVG plain (pas @visx/heatmap qui ajoute des contraintes inutiles
 * pour notre layout matrix simple). Tooltip via @visx/tooltip pour cohérence.
 * Si > 5000 cells, on bascule en "dense mode" sans bordures.
 */
import { localPoint } from "@visx/event";
import { Group } from "@visx/group";
import { useTooltip } from "@visx/tooltip";
import { useMemo, useState } from "react";

import { AXIS_LABEL, AXIS_TICK, GRID, SEQUENTIAL_BLUES } from "@/lib/charts/colors";
import { cn } from "@/lib/cn";

import type { HeatmapRow } from "@/hooks/queries/useCrawlHeatmap";

import { ChartTooltip, TooltipRow } from "./ChartTooltip";

interface CrawlHeatmapProps {
  width: number;
  height: number;
  days: string[];
  rows: HeatmapRow[];
  max: number;
  /** Marge supplémentaire à gauche pour les labels longs. */
  labelWidth?: number;
  /** Callback click cellule (URL/jour) → drill explore. */
  onCellClick?: (row: HeatmapRow, day: string, value: number) => void;
}

interface TooltipDatum {
  row: HeatmapRow;
  day: string;
  value: number;
}

/** Interpole entre les stops de la palette séquentielle. */
function colorForValue(v: number, max: number): string {
  if (max <= 0 || v <= 0) return SEQUENTIAL_BLUES[0]!;
  const t = Math.min(1, v / max);
  const stops = SEQUENTIAL_BLUES;
  const idx = t * (stops.length - 1);
  const lo = Math.floor(idx);
  const hi = Math.min(lo + 1, stops.length - 1);
  return t === 1 ? stops[stops.length - 1]! : (idx - lo < 0.5 ? stops[lo]! : stops[hi]!);
}

function truncate(s: string, n: number) {
  return s.length <= n ? s : s.slice(0, n - 1) + "…";
}

export function CrawlHeatmap({
  width,
  height,
  days,
  rows,
  max,
  labelWidth = 200,
  onCellClick,
}: CrawlHeatmapProps) {
  const padTop = 24;
  const padBottom = 26;
  const padRight = 12;
  const innerW = Math.max(0, width - labelWidth - padRight);
  const innerH = Math.max(0, height - padTop - padBottom);
  const cellW = days.length > 0 ? innerW / days.length : 0;
  const cellH = rows.length > 0 ? innerH / rows.length : 0;
  const dense = days.length * rows.length > 5000;

  const tooltip = useTooltip<TooltipDatum>();
  const [hover, setHover] = useState<{ r: number; c: number } | null>(null);

  const dayLabelEvery = useMemo(
    () => Math.max(1, Math.ceil(days.length / 8)),
    [days.length],
  );

  if (rows.length === 0 || days.length === 0) {
    return (
      <div
        className="flex items-center justify-center text-[12px] italic text-text-3"
        style={{ width, height }}
      >
        Pas de données heatmap.
      </div>
    );
  }

  return (
    <div className="relative" style={{ width, height }}>
      <svg
        width={width}
        height={height}
        role="img"
        aria-label={`Heatmap ${rows.length} URLs × ${days.length} jours, max ${max} hits`}
      >
        <Group left={labelWidth} top={padTop}>
          {rows.map((row, ri) =>
            row.values.map((v, ci) => {
              const isHover = hover?.r === ri && hover?.c === ci;
              return (
                <rect
                  key={`${ri}-${ci}`}
                  x={ci * cellW}
                  y={ri * cellH}
                  width={Math.max(0, cellW - (dense ? 0 : 1))}
                  height={Math.max(0, cellH - (dense ? 0 : 1))}
                  fill={colorForValue(v, max)}
                  stroke={isHover ? "#101828" : "transparent"}
                  strokeWidth={isHover ? 1.5 : 0}
                  className={cn(onCellClick && "cursor-pointer")}
                  onMouseMove={(e) => {
                    const pt = localPoint(e);
                    if (!pt) return;
                    setHover({ r: ri, c: ci });
                    tooltip.showTooltip({
                      tooltipLeft: pt.x,
                      tooltipTop: pt.y,
                      tooltipData: { row, day: days[ci]!, value: v },
                    });
                  }}
                  onMouseLeave={() => {
                    setHover(null);
                    tooltip.hideTooltip();
                  }}
                  onClick={() => onCellClick?.(row, days[ci]!, v)}
                />
              );
            }),
          )}
        </Group>

        {/* row labels (à gauche) */}
        {rows.map((row, ri) => (
          <text
            key={`l${ri}`}
            x={labelWidth - 8}
            y={padTop + ri * cellH + cellH / 2 + 3}
            textAnchor="end"
            fontSize="10"
            fill={AXIS_LABEL}
            fontFamily="ui-monospace,monospace"
          >
            {truncate(row.label, 28)}
          </text>
        ))}

        {/* day labels (en bas) */}
        {days.map((d, ci) =>
          ci % dayLabelEvery === 0 || ci === days.length - 1 ? (
            <text
              key={`d${ci}`}
              x={labelWidth + ci * cellW + cellW / 2}
              y={height - 8}
              textAnchor="middle"
              fontSize="9"
              fill={AXIS_TICK}
              fontFamily="ui-monospace,monospace"
            >
              {d.slice(5)}
            </text>
          ) : null,
        )}

        {/* sr-only data table for a11y */}
        <foreignObject x={0} y={0} width={1} height={1} aria-hidden={false}>
          <table className="sr-only">
            <caption>Heatmap URL × jour, valeurs en hits</caption>
            <thead>
              <tr>
                <th>URL</th>
                {days.map((d) => (
                  <th key={d}>{d}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.key}>
                  <th>{row.label}</th>
                  {row.values.map((v, i) => (
                    <td key={i}>{v}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </foreignObject>

        {/* gridline anti-bleed */}
        <line
          x1={labelWidth}
          y1={padTop}
          x2={labelWidth}
          y2={height - padBottom}
          stroke={GRID}
          strokeWidth={1}
        />
      </svg>

      {tooltip.tooltipOpen && tooltip.tooltipData && (
        <ChartTooltip
          top={tooltip.tooltipTop}
          left={tooltip.tooltipLeft}
        >
          <div className="space-y-1">
            <div className="font-bold text-text">
              {truncate(tooltip.tooltipData.row.label, 60)}
            </div>
            <TooltipRow
              label="Jour"
              value={tooltip.tooltipData.day}
            />
            <TooltipRow
              label="Hits"
              value={tooltip.tooltipData.value.toLocaleString("fr-FR")}
            />
          </div>
        </ChartTooltip>
      )}
    </div>
  );
}

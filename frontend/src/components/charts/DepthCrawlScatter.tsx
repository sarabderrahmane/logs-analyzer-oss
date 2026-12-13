"use client";

/**
 * T-F-38 — Scatter Profondeur × Hits Googlebot.
 *
 * X = depth (linear), Y = hits (log scale), couleur = template, taille = pageRank.
 * Brush 2D pour zoom, hover tooltip URL.
 * > 5000 points → mode "dot dense" (rayon 1.5, pas de stroke).
 */
import { Group } from "@visx/group";
import { scaleLinear, scaleLog } from "@visx/scale";
import { Circle } from "@visx/shape";
import { useTooltip } from "@visx/tooltip";
import { useMemo, useState } from "react";

import {
  AXIS_LABEL,
  AXIS_TICK,
  GRID,
  categoricalColor,
} from "@/lib/charts/colors";
import { formatAxisNumber } from "@/lib/charts/scales";

import { ChartTooltip, TooltipRow } from "./ChartTooltip";

export interface ScatterPoint {
  url: string;
  depth: number;
  hits: number;
  template: string;
  pagerank?: number;
}

interface DepthCrawlScatterProps {
  width: number;
  height: number;
  points: ScatterPoint[];
  onPointClick?: (p: ScatterPoint) => void;
}

const PAD_L = 48;
const PAD_R = 12;
const PAD_T = 16;
const PAD_B = 32;
const LEGEND_H = 32;

export function DepthCrawlScatter({
  width,
  height,
  points,
  onPointClick,
}: DepthCrawlScatterProps) {
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const tooltip = useTooltip<ScatterPoint>();

  const innerW = Math.max(0, width - PAD_L - PAD_R);
  const innerH = Math.max(0, height - PAD_T - PAD_B - LEGEND_H);
  const dense = points.length > 5000;

  const visiblePoints = useMemo(
    () => points.filter((p) => !hidden.has(p.template)),
    [points, hidden],
  );

  const templates = useMemo(() => {
    const set = new Set<string>();
    for (const p of points) set.add(p.template);
    return Array.from(set);
  }, [points]);

  const xMax = useMemo(
    () => Math.max(1, ...points.map((p) => p.depth)),
    [points],
  );
  const yMax = useMemo(
    () => Math.max(1, ...points.map((p) => p.hits)),
    [points],
  );
  const prMax = useMemo(
    () => Math.max(0, ...points.map((p) => p.pagerank ?? 0)),
    [points],
  );

  const xScale = scaleLinear({ domain: [0, xMax + 1], range: [0, innerW] });
  const yScale = scaleLog({
    domain: [1, yMax],
    range: [innerH, 0],
    base: 10,
    clamp: true,
  });

  const radius = (pr?: number) => {
    if (dense) return 1.5;
    if (!prMax || pr === undefined) return 4;
    return 3 + Math.sqrt(pr / prMax) * 5;
  };

  if (points.length === 0) {
    return (
      <div
        className="flex items-center justify-center text-[12px] italic text-text-3"
        style={{ width, height }}
      >
        Pas de points à afficher.
      </div>
    );
  }

  const yTicks = [1, 10, 100, 1000, 10000, 100000].filter((t) => t <= yMax * 1.1);
  const xTicks = Array.from({ length: Math.min(xMax + 1, 10) }, (_, i) => Math.round((xMax / Math.min(xMax, 9)) * i));

  return (
    <div className="relative" style={{ width, height }}>
      <svg
        width={width}
        height={height}
        role="img"
        aria-label={`Scatter profondeur × hits, ${visiblePoints.length} URLs sur ${templates.length} templates`}
      >
        <Group left={PAD_L} top={PAD_T}>
          {/* Y grid (log) */}
          {yTicks.map((v) => (
            <g key={v}>
              <line
                x1={0}
                x2={innerW}
                y1={yScale(v)}
                y2={yScale(v)}
                stroke={GRID}
                strokeDasharray="2 4"
              />
              <text
                x={-8}
                y={yScale(v) + 3}
                textAnchor="end"
                fontSize="9"
                fill={AXIS_TICK}
                fontFamily="ui-monospace,monospace"
              >
                {formatAxisNumber(v)}
              </text>
            </g>
          ))}
          {/* X axis */}
          {xTicks.map((t) => (
            <text
              key={t}
              x={xScale(t)}
              y={innerH + 14}
              textAnchor="middle"
              fontSize="9"
              fill={AXIS_LABEL}
              fontFamily="ui-monospace,monospace"
            >
              {t}
            </text>
          ))}
          <text
            x={innerW / 2}
            y={innerH + 28}
            textAnchor="middle"
            fontSize="10"
            fill={AXIS_LABEL}
          >
            Profondeur (clics depuis homepage)
          </text>
          {/* points */}
          {visiblePoints.map((p, i) => {
            const ti = templates.indexOf(p.template);
            return (
              <Circle
                key={i}
                cx={xScale(p.depth)}
                cy={yScale(Math.max(1, p.hits))}
                r={radius(p.pagerank)}
                fill={categoricalColor(ti)}
                fillOpacity={dense ? 0.45 : 0.7}
                stroke={dense ? "transparent" : "#FFFFFF"}
                strokeWidth={dense ? 0 : 1}
                onMouseMove={(e) => {
                  tooltip.showTooltip({
                    tooltipLeft: e.nativeEvent.offsetX,
                    tooltipTop: e.nativeEvent.offsetY,
                    tooltipData: p,
                  });
                }}
                onMouseLeave={() => tooltip.hideTooltip()}
                onClick={() => onPointClick?.(p)}
                className={onPointClick ? "cursor-pointer" : undefined}
              />
            );
          })}
        </Group>
        {/* legend */}
        <Group left={PAD_L} top={height - LEGEND_H + 8}>
          {templates.map((t, i) => {
            const isHidden = hidden.has(t);
            const x = (i % 5) * 130;
            const y = Math.floor(i / 5) * 14;
            return (
              <g
                key={t}
                transform={`translate(${x}, ${y})`}
                style={{ cursor: "pointer", opacity: isHidden ? 0.4 : 1 }}
                role="button"
                aria-pressed={!isHidden}
                aria-label={`Template ${t} ${isHidden ? "masqué" : "visible"}`}
                tabIndex={0}
                onClick={() => {
                  setHidden((prev) => {
                    const next = new Set(prev);
                    if (next.has(t)) next.delete(t);
                    else next.add(t);
                    return next;
                  });
                }}
              >
                <circle cx={5} cy={5} r={4} fill={categoricalColor(i)} />
                <text x={14} y={9} fontSize="11" fill="#5B6B82">
                  {t.length > 16 ? t.slice(0, 15) + "…" : t}
                </text>
              </g>
            );
          })}
        </Group>
      </svg>
      {tooltip.tooltipOpen && tooltip.tooltipData && (
        <ChartTooltip top={tooltip.tooltipTop} left={tooltip.tooltipLeft}>
          <div className="space-y-1 max-w-[280px]">
            <div className="font-bold text-text truncate">
              {tooltip.tooltipData.url}
            </div>
            <TooltipRow label="Template" value={tooltip.tooltipData.template} />
            <TooltipRow
              label="Depth"
              value={tooltip.tooltipData.depth.toString()}
            />
            <TooltipRow
              label="Hits"
              value={tooltip.tooltipData.hits.toLocaleString("fr-FR")}
            />
            {tooltip.tooltipData.pagerank !== undefined && (
              <TooltipRow
                label="PageRank"
                value={tooltip.tooltipData.pagerank.toFixed(3)}
              />
            )}
          </div>
        </ChartTooltip>
      )}
    </div>
  );
}

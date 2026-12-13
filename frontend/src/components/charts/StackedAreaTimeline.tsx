"use client";

/**
 * T-F-40 — Stacked area timeline multi-séries (bots/status/templates).
 *
 * @visx/scale + @visx/shape AreaStack. Tooltip avec breakdown au hover.
 * Toggle série via legend click.
 */
import { Group } from "@visx/group";
import { scaleLinear, scaleTime } from "@visx/scale";
import { AreaStack, Bar } from "@visx/shape";
import { useTooltip } from "@visx/tooltip";
import { stack, stackOrderNone } from "d3-shape";
import { bisector } from "d3-array";
import { useMemo, useState } from "react";

import {
  AXIS_LABEL,
  AXIS_TICK,
  GRID,
  categoricalColor,
} from "@/lib/charts/colors";
import { formatAxisNumber, niceTicks } from "@/lib/charts/scales";

import { ChartTooltip, TooltipRow } from "./ChartTooltip";

export interface StackedPoint {
  /** Date / day string YYYY-MM-DD */
  day: string;
  /** key → value */
  values: Record<string, number>;
}

interface StackedAreaTimelineProps {
  width: number;
  height: number;
  points: StackedPoint[];
  /** Liste ordonnée des séries (clé → label). */
  series: { key: string; label: string }[];
}

const PAD_L = 48;
const PAD_R = 12;
const PAD_T = 16;
const PAD_B = 28;
const LEGEND_H = 28;

export function StackedAreaTimeline({
  width,
  height,
  points,
  series,
}: StackedAreaTimelineProps) {
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const tooltip = useTooltip<{ day: string; values: Record<string, number> }>();

  const visibleSeries = series.filter((s) => !hidden.has(s.key));
  const innerW = Math.max(0, width - PAD_L - PAD_R);
  const innerH = Math.max(0, height - PAD_T - PAD_B - LEGEND_H);

  const domain = useMemo(() => {
    if (points.length === 0) return [new Date(), new Date()] as [Date, Date];
    return [
      new Date(points[0]!.day),
      new Date(points[points.length - 1]!.day),
    ] as [Date, Date];
  }, [points]);

  const xScale = scaleTime({ domain, range: [0, innerW] });

  const rowsForStack = useMemo(
    () =>
      points.map((p) => ({
        day: p.day,
        ts: new Date(p.day).getTime(),
        ...visibleSeries.reduce(
          (acc, s) => {
            acc[s.key] = p.values[s.key] ?? 0;
            return acc;
          },
          {} as Record<string, number>,
        ),
      })),
    [points, visibleSeries],
  );

  const stacked = useMemo(() => {
    if (visibleSeries.length === 0 || rowsForStack.length === 0) return [];
    const gen = stack<typeof rowsForStack[number]>()
      .keys(visibleSeries.map((s) => s.key))
      .order(stackOrderNone);
    return gen(rowsForStack);
  }, [rowsForStack, visibleSeries]);

  const yMax = useMemo(() => {
    let m = 0;
    for (const layer of stacked) {
      for (const seg of layer) {
        if (seg[1] > m) m = seg[1];
      }
    }
    return m;
  }, [stacked]);

  const yScale = scaleLinear({ domain: [0, yMax || 1], range: [innerH, 0], nice: false });
  const ticks = niceTicks(yMax || 1, 4);

  if (points.length === 0 || series.length === 0) {
    return (
      <div
        className="flex items-center justify-center text-[12px] italic text-text-3"
        style={{ width, height }}
      >
        Pas de données.
      </div>
    );
  }

  const handleMove = (e: React.MouseEvent<SVGElement>) => {
    const rect = (e.currentTarget as SVGElement).getBoundingClientRect();
    const xRel = e.clientX - rect.left - PAD_L;
    if (xRel < 0 || xRel > innerW) return;
    const t = xScale.invert(xRel);
    const bis = bisector<typeof rowsForStack[number], Date>((d) => new Date(d.day)).left;
    const idx = Math.min(rowsForStack.length - 1, Math.max(0, bis(rowsForStack, t)));
    const row = rowsForStack[idx];
    if (!row) return;
    tooltip.showTooltip({
      tooltipLeft: PAD_L + xScale(new Date(row.day)),
      tooltipTop: PAD_T,
      tooltipData: { day: row.day, values: { ...row } as unknown as Record<string, number> },
    });
  };

  return (
    <div className="relative" style={{ width, height }}>
      <svg
        width={width}
        height={height}
        role="img"
        aria-label={`Stacked area timeline, ${visibleSeries.length} séries actives sur ${points.length} jours`}
        onMouseMove={handleMove}
        onMouseLeave={() => tooltip.hideTooltip()}
      >
        {/* Grid + Y axis */}
        <Group left={PAD_L} top={PAD_T}>
          {ticks.map((v) => (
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
          <AreaStack
            keys={visibleSeries.map((s) => s.key)}
            data={rowsForStack}
            x={(d) => xScale(new Date(d.data.day))}
            y0={(d) => yScale(d[0])}
            y1={(d) => yScale(d[1])}
          >
            {({ stacks, path }) =>
              stacks.map((s, i) => (
                <path
                  key={s.key}
                  d={path(s) ?? ""}
                  fill={categoricalColor(i)}
                  fillOpacity={0.85}
                  stroke={categoricalColor(i)}
                  strokeWidth={1}
                />
              ))
            }
          </AreaStack>
          <Bar
            width={innerW}
            height={innerH}
            fill="transparent"
          />
        </Group>
        {/* X axis labels */}
        <Group left={PAD_L} top={PAD_T + innerH + 4}>
          {points.map((p, i) => {
            const every = Math.max(1, Math.ceil(points.length / 6));
            if (i % every !== 0 && i !== points.length - 1) return null;
            return (
              <text
                key={i}
                x={xScale(new Date(p.day))}
                y={14}
                textAnchor="middle"
                fontSize="9"
                fill={AXIS_LABEL}
                fontFamily="ui-monospace,monospace"
              >
                {p.day.slice(5)}
              </text>
            );
          })}
        </Group>
        {/* Legend (cliquable) */}
        <Group left={PAD_L} top={height - LEGEND_H + 6}>
          {series.map((s, i) => {
            const isHidden = hidden.has(s.key);
            const x = (i % 5) * 130;
            const y = Math.floor(i / 5) * 14;
            return (
              <g
                key={s.key}
                transform={`translate(${x}, ${y})`}
                style={{ cursor: "pointer", opacity: isHidden ? 0.4 : 1 }}
                onClick={(e) => {
                  e.stopPropagation();
                  setHidden((prev) => {
                    const next = new Set(prev);
                    if (next.has(s.key)) next.delete(s.key);
                    else next.add(s.key);
                    return next;
                  });
                }}
                role="button"
                aria-pressed={!isHidden}
                aria-label={`Série ${s.label} ${isHidden ? "masquée" : "visible"}`}
                tabIndex={0}
              >
                <rect width={10} height={10} fill={categoricalColor(i)} />
                <text x={14} y={9} fontSize="11" fill="#5B6B82">
                  {s.label}
                </text>
              </g>
            );
          })}
        </Group>
      </svg>
      {tooltip.tooltipOpen && tooltip.tooltipData && (
        <ChartTooltip top={tooltip.tooltipTop} left={tooltip.tooltipLeft}>
          <div className="space-y-1 min-w-[180px]">
            <div className="font-bold text-text">{tooltip.tooltipData.day}</div>
            {visibleSeries.map((s, i) => (
              <TooltipRow
                key={s.key}
                color={categoricalColor(i)}
                label={s.label}
                value={(tooltip.tooltipData?.values[s.key] ?? 0).toLocaleString(
                  "fr-FR",
                )}
              />
            ))}
          </div>
        </ChartTooltip>
      )}
    </div>
  );
}

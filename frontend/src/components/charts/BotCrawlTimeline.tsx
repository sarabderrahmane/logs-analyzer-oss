"use client";

/**
 * F5-01 — Multi-series timeline crawl par bot family.
 *
 * Une ligne par famille (couleur dédiée), légende interactive (toggle on/off
 * par checkbox + clic), brush horizontal pour zoomer une période. Pensé
 * pour répondre à la demande user "le graphe de crawl de chaque agent avec
 * la possibilité d'ajouter des bots ou d'enlever avec chacun dans une couleur".
 *
 * Visx primitives :
 *   - @visx/scale : scaleTime + scaleLinear
 *   - @visx/shape : LinePath par série
 *   - @visx/brush : Brush horizontal pour zoom
 *
 * WCAG : aria-label par série + sr-only data table + keyboard nav legend.
 */
import { Brush } from "@visx/brush";
import type { Bounds } from "@visx/brush/lib/types";
import { Group } from "@visx/group";
import { scaleLinear, scaleTime } from "@visx/scale";
import { Bar, LinePath } from "@visx/shape";
import { useTooltip } from "@visx/tooltip";
import { bisector } from "d3-array";
import { useCallback, useMemo, useState } from "react";

import { AXIS_LABEL, AXIS_TICK, GRID, botColor } from "@/lib/charts/colors";
import { formatAxisNumber, niceTicks } from "@/lib/charts/scales";
import { cn } from "@/lib/cn";

import { ChartTooltip, TooltipRow } from "./ChartTooltip";

export interface BotSeries {
  /** Identifiant normalisé : "googlebot", "gptbot"... */
  family: string;
  /** Label affiché dans la légende ("Googlebot"). */
  label: string;
  /** Hint couleur côté backend (peut être null). */
  colorHint?: string | null;
  /** Points triés par jour. */
  points: { day: string; hits: number }[];
}

interface BotCrawlTimelineProps {
  width: number;
  height: number;
  /** Les séries livrées par le backend. */
  data: BotSeries[];
  /** Familles initialement actives (toggle on). Default = toutes. */
  initialFamilies?: string[];
  /** Callback toggle (montée → série visible, descente → masquée). */
  onFamilyToggle?: (family: string, visible: boolean) => void;
  /** Callback brush (`null` = reset). */
  onBrush?: (range: { from: string; to: string } | null) => void;
}

const PAD_L = 52;
const PAD_R = 12;
const PAD_T = 10;
const PAD_B = 26;
const LEGEND_H = 36;
const BRUSH_H = 48;
const BRUSH_GAP = 12;

interface RowDatum {
  ts: number;
  day: string;
  values: Record<string, number>;
}

export function BotCrawlTimeline({
  width,
  height,
  data,
  initialFamilies,
  onFamilyToggle,
  onBrush,
}: BotCrawlTimelineProps) {
  const allFamilies = useMemo(() => data.map((s) => s.family), [data]);

  const [hidden, setHidden] = useState<Set<string>>(() => {
    if (!initialFamilies) return new Set();
    const initial = new Set(initialFamilies);
    return new Set(allFamilies.filter((f) => !initial.has(f)));
  });
  const [brushRange, setBrushRange] = useState<[Date, Date] | null>(null);
  const tooltip = useTooltip<{ day: string; values: Record<string, number> }>();

  const visibleSeries = useMemo(
    () => data.filter((s) => !hidden.has(s.family)),
    [data, hidden],
  );

  // Aggrège les points par jour (chaque série peut avoir des jours distincts)
  const rows = useMemo<RowDatum[]>(() => {
    if (data.length === 0) return [];
    const byDay = new Map<string, Record<string, number>>();
    for (const s of data) {
      for (const p of s.points) {
        const cur = byDay.get(p.day) ?? {};
        cur[s.family] = p.hits;
        byDay.set(p.day, cur);
      }
    }
    return Array.from(byDay.entries())
      .map(([day, values]) => ({ day, ts: new Date(day).getTime(), values }))
      .sort((a, b) => a.ts - b.ts);
  }, [data]);

  const innerW = Math.max(0, width - PAD_L - PAD_R);
  const mainH = Math.max(
    0,
    height - PAD_T - PAD_B - LEGEND_H - BRUSH_H - BRUSH_GAP,
  );
  const brushTop = PAD_T + LEGEND_H + mainH + BRUSH_GAP;

  const fullDomain = useMemo<[Date, Date]>(() => {
    if (rows.length === 0) {
      const now = new Date();
      return [now, now];
    }
    return [new Date(rows[0]!.day), new Date(rows[rows.length - 1]!.day)];
  }, [rows]);

  const xDomain: [Date, Date] = brushRange ?? fullDomain;
  const xScale = useMemo(
    () => scaleTime({ domain: xDomain, range: [0, innerW] }),
    [xDomain, innerW],
  );

  const visibleRows = useMemo(() => {
    if (!brushRange) return rows;
    const [a, b] = brushRange;
    return rows.filter((r) => r.ts >= a.getTime() && r.ts <= b.getTime());
  }, [rows, brushRange]);

  const yMax = useMemo(() => {
    let m = 0;
    for (const r of visibleRows) {
      for (const s of visibleSeries) {
        const v = r.values[s.family] ?? 0;
        if (v > m) m = v;
      }
    }
    return m;
  }, [visibleRows, visibleSeries]);

  const yScale = useMemo(
    () => scaleLinear({ domain: [0, yMax || 1], range: [mainH, 0], nice: true }),
    [yMax, mainH],
  );

  const ticks = useMemo(() => niceTicks(yMax || 1, 4), [yMax]);

  const xScaleBrush = useMemo(
    () => scaleTime({ domain: fullDomain, range: [0, innerW] }),
    [fullDomain, innerW],
  );
  const yScaleBrush = useMemo(
    () => scaleLinear({ domain: [0, yMax || 1], range: [BRUSH_H, 0] }),
    [yMax],
  );

  const handleBrush = useCallback(
    (b: Bounds | null) => {
      if (!b || (b.x0 === b.x1 && b.y0 === b.y1)) {
        setBrushRange(null);
        onBrush?.(null);
        return;
      }
      const from = new Date(b.x0);
      const to = new Date(b.x1);
      setBrushRange([from, to]);
      onBrush?.({
        from: from.toISOString().slice(0, 10),
        to: to.toISOString().slice(0, 10),
      });
    },
    [onBrush],
  );

  const toggleFamily = useCallback(
    (family: string) => {
      setHidden((prev) => {
        const next = new Set(prev);
        let visible: boolean;
        if (next.has(family)) {
          next.delete(family);
          visible = true;
        } else {
          next.add(family);
          visible = false;
        }
        onFamilyToggle?.(family, visible);
        return next;
      });
    },
    [onFamilyToggle],
  );

  const onMouseMove = useCallback(
    (e: React.MouseEvent<SVGElement>) => {
      if (visibleRows.length === 0) return;
      const rect = (e.currentTarget as SVGElement).getBoundingClientRect();
      const xRel = e.clientX - rect.left - PAD_L;
      if (xRel < 0 || xRel > innerW) return;
      const t = xScale.invert(xRel);
      const bis = bisector<RowDatum, Date>((d) => new Date(d.day)).left;
      const idx = Math.min(
        visibleRows.length - 1,
        Math.max(0, bis(visibleRows, t)),
      );
      const row = visibleRows[idx];
      if (!row) return;
      tooltip.showTooltip({
        tooltipLeft: PAD_L + xScale(new Date(row.day)),
        tooltipTop: PAD_T + LEGEND_H + 6,
        tooltipData: { day: row.day, values: row.values },
      });
    },
    [visibleRows, innerW, xScale, tooltip],
  );

  if (data.length === 0) {
    return (
      <div
        className="flex items-center justify-center text-[12px] italic text-text-3"
        style={{ width, height }}
      >
        Pas de données crawl par bot.
      </div>
    );
  }

  const xAxisTickEvery = Math.max(1, Math.ceil(visibleRows.length / 6));

  return (
    <div className="relative" style={{ width, height }}>
      {/* Légende interactive HTML — keyboard nav + checkbox */}
      <div
        role="group"
        aria-label="Filtrer les bot families"
        className="flex flex-wrap items-center gap-1 px-1"
        style={{ height: LEGEND_H }}
      >
        {data.map((s, i) => {
          const color = botColor(s.family, i, s.colorHint);
          const isHidden = hidden.has(s.family);
          return (
            <button
              key={s.family}
              type="button"
              role="checkbox"
              aria-checked={!isHidden}
              aria-label={`${s.label} — ${isHidden ? "masqué" : "visible"}`}
              onClick={() => toggleFamily(s.family)}
              className={cn(
                "inline-flex items-center gap-1.5 rounded border px-2 py-1 text-[11px] font-medium",
                "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue",
                isHidden
                  ? "border-line text-text-3 line-through"
                  : "border-line text-text",
              )}
            >
              <span
                aria-hidden
                className="block h-2.5 w-2.5 rounded-sm"
                style={{ background: isHidden ? "transparent" : color, border: `1px solid ${color}` }}
              />
              {s.label}
            </button>
          );
        })}
      </div>

      <svg
        width={width}
        height={height - LEGEND_H}
        role="img"
        aria-label={`Crawl par bot, ${visibleSeries.length} séries actives sur ${data.length}`}
        onMouseMove={onMouseMove}
        onMouseLeave={() => tooltip.hideTooltip()}
        style={{ display: "block" }}
      >
        {/* Grille + Y axis */}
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

          {/* Une LinePath par série visible */}
          {visibleSeries.map((s, i) => {
            const palIdx = data.findIndex((x) => x.family === s.family);
            const color = botColor(s.family, palIdx >= 0 ? palIdx : i, s.colorHint);
            const seriesRows = visibleRows.filter(
              (r) => r.values[s.family] !== undefined,
            );
            return (
              <LinePath<RowDatum>
                key={s.family}
                data={seriesRows}
                x={(d) => xScale(new Date(d.day))}
                y={(d) => yScale(d.values[s.family] ?? 0)}
                stroke={color}
                strokeWidth={1.8}
                strokeOpacity={0.9}
                aria-label={`Série ${s.label}`}
              />
            );
          })}

          {/* X axis ticks */}
          {visibleRows.map((r, i) => {
            if (i % xAxisTickEvery !== 0 && i !== visibleRows.length - 1) {
              return null;
            }
            return (
              <text
                key={r.day}
                x={xScale(new Date(r.day))}
                y={mainH + 14}
                textAnchor="middle"
                fontSize="9"
                fill={AXIS_LABEL}
                fontFamily="ui-monospace,monospace"
              >
                {r.day.slice(5)}
              </text>
            );
          })}

          {/* Capture mouse */}
          <Bar width={innerW} height={mainH} fill="transparent" />
        </Group>

        {/* Brush */}
        <Group left={PAD_L} top={brushTop}>
          <rect
            x={0}
            y={0}
            width={innerW}
            height={BRUSH_H}
            fill="#EEF2F6"
            stroke={GRID}
          />
          {/* sparkline brush : superpose les séries */}
          {data.map((s, i) => {
            const color = botColor(s.family, i, s.colorHint);
            return (
              <LinePath<{ day: string; hits: number }>
                key={`brush-${s.family}`}
                data={s.points}
                x={(d) => xScaleBrush(new Date(d.day))}
                y={(d) => yScaleBrush(d.hits)}
                stroke={color}
                strokeWidth={1}
                strokeOpacity={0.5}
              />
            );
          })}
          <Brush
            xScale={xScaleBrush}
            yScale={yScaleBrush}
            width={innerW}
            height={BRUSH_H}
            margin={{ top: 0, right: 0, bottom: 0, left: 0 }}
            handleSize={6}
            resizeTriggerAreas={["left", "right"]}
            brushDirection="horizontal"
            onChange={handleBrush}
            onClick={() => {
              setBrushRange(null);
              onBrush?.(null);
            }}
            selectedBoxStyle={{
              fill: "#3B82F6",
              fillOpacity: 0.15,
              stroke: "#3B82F6",
              strokeWidth: 1,
            }}
            useWindowMoveEvents
          />
        </Group>

        {/* sr-only data table */}
        <foreignObject x={0} y={0} width={1} height={1}>
          <table className="sr-only">
            <caption>Crawl par bot family</caption>
            <thead>
              <tr>
                <th>Jour</th>
                {data.map((s) => (
                  <th key={s.family}>{s.label}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.day}>
                  <th>{r.day}</th>
                  {data.map((s) => (
                    <td key={s.family}>{r.values[s.family] ?? 0}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </foreignObject>
      </svg>

      {tooltip.tooltipOpen && tooltip.tooltipData && (
        <ChartTooltip top={tooltip.tooltipTop} left={tooltip.tooltipLeft}>
          <div className="space-y-1 min-w-[180px]">
            <div className="font-bold text-text">{tooltip.tooltipData.day}</div>
            {visibleSeries.map((s, i) => {
              const palIdx = data.findIndex((x) => x.family === s.family);
              const color = botColor(s.family, palIdx >= 0 ? palIdx : i, s.colorHint);
              return (
                <TooltipRow
                  key={s.family}
                  color={color}
                  label={s.label}
                  value={(tooltip.tooltipData?.values[s.family] ?? 0).toLocaleString(
                    "fr-FR",
                  )}
                />
              );
            })}
          </div>
        </ChartTooltip>
      )}
    </div>
  );
}

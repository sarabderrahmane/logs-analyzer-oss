"use client";

import { useEffect, useState } from "react";

import { cn } from "@/lib/cn";

/* ============================================================================
 * NOTE T-F-03 — les `style={{}}` qui restent ici sont des cas SVG/dynamic
 * justifiés (color/filter/dashoffset/width pilotés par valeurs runtime).
 * Tailwind ne peut pas pré-générer des classes pour des valeurs purement
 * dynamiques. Tous les containers (div) de layout sont passés en
 * className.
 * ============================================================================ */

/* ============================================================================
 * Donut score (used for crawl-budget ratio)
 * ============================================================================ */

interface DonutScoreProps {
  value: number;
  max?: number;
  size?: number;
  label?: string;
  sublabel?: string;
  color: string;
}

export function DonutScore({
  value,
  max = 100,
  size = 200,
  label,
  sublabel,
  color,
}: DonutScoreProps) {
  const r = size / 2 - 16;
  const c = 2 * Math.PI * r;
  const off = c * (1 - value / max);
  const [animOff, setAnimOff] = useState(c);
  useEffect(() => {
    const t = setTimeout(() => setAnimOff(off), 100);
    return () => clearTimeout(t);
  }, [off]);
  return (
    <div
      role="img"
      aria-label={`${label ? `${label} — ` : ""}${value}% ${sublabel ?? ""}`.trim()}
      className="relative"
      style={{ width: size, height: size }}
    >
      <svg
        width={size}
        height={size}
        className="-rotate-90"
        aria-hidden
      >
        <defs>
          <linearGradient id="donut-grad" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor={color} stopOpacity="1" />
            <stop offset="100%" stopColor={color} stopOpacity="0.6" />
          </linearGradient>
        </defs>
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          stroke="#EEF2F6"
          strokeWidth="12"
          fill="none"
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          stroke="url(#donut-grad)"
          strokeWidth="12"
          fill="none"
          strokeDasharray={c}
          strokeDashoffset={animOff}
          strokeLinecap="round"
          style={{
            transition: "stroke-dashoffset 1.4s cubic-bezier(0.16,0.84,0.32,1)",
          }}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <div className="text-[48px] font-bold leading-none tabular-nums text-text">
          {value}
          <span className="ml-1 text-[18px] text-text-5">%</span>
        </div>
        <div className="mt-1.5 text-[9.5px] font-semibold uppercase tracking-[0.18em] text-text-4">
          {sublabel ?? "ratio"}
        </div>
        {label && (
          <div
            className="mt-2 text-[12px] font-semibold"
            style={{ color }}
          >
            {label}
          </div>
        )}
      </div>
    </div>
  );
}

/* ============================================================================
 * Horizontal bar chart
 * ============================================================================ */

interface HBar {
  label: string;
  value: number;
  color: string;
  sublabel?: string;
}

interface HBarChartProps {
  bars: HBar[];
  max?: number;
  unit?: string;
  height?: number;
  formatValue?: (n: number) => string;
}

export function HBarChart({
  bars,
  max,
  unit = "",
  height = 28,
  formatValue,
}: HBarChartProps) {
  const m = max ?? Math.max(...bars.map((b) => b.value), 1);
  return (
    <div className="flex flex-col gap-3">
      {bars.map((b, i) => {
        const pct = (b.value / m) * 100;
        return (
          <div
            key={i}
            className="grid grid-cols-[minmax(120px,160px)_1fr_80px] items-center gap-3"
          >
            <div>
              <div className="overflow-hidden text-ellipsis whitespace-nowrap text-[12px] font-semibold text-text-2">
                {b.label}
              </div>
              {b.sublabel && (
                <div className="mt-0.5 text-[10px] text-text-4">
                  {b.sublabel}
                </div>
              )}
            </div>
            <div
              className="relative overflow-hidden rounded bg-bg-3"
              style={{ height }}
            >
              <div
                className="absolute inset-y-0 left-0 transition-[width] duration-1000 ease-out"
                style={{
                  width: `${pct}%`,
                  background: `linear-gradient(90deg, ${b.color}AA, ${b.color})`,
                  boxShadow: `inset 0 0 0 1px ${b.color}`,
                }}
              />
            </div>
            <div className="text-right font-mono text-[13px] font-bold text-text">
              {formatValue ? formatValue(b.value) : b.value.toLocaleString("fr-FR")}
              {unit}
            </div>
          </div>
        );
      })}
    </div>
  );
}

/* ============================================================================
 * Stacked bar (waste segments)
 * ============================================================================ */

interface StackedSeg {
  label: string;
  value: number;
  color: string;
}

interface StackedBarProps {
  segments: StackedSeg[];
  height?: number;
  legendBelow?: boolean;
}

const fmt = (n: number) => n.toLocaleString("fr-FR");

export function StackedBar({
  segments,
  height = 36,
  legendBelow = true,
}: StackedBarProps) {
  const total = segments.reduce((s, x) => s + x.value, 0) || 1;
  return (
    <div>
      <div
        className="flex overflow-hidden rounded-md bg-bg-3"
        style={{ height }}
      >
        {segments.map((s, i) => (
          <div
            key={i}
            title={`${s.label}: ${fmt(s.value)}`}
            className={cn(
              "flex items-center justify-center overflow-hidden",
              "font-mono text-[11px] font-bold text-text",
              "transition-[width] duration-1000 ease-out",
              i < segments.length - 1 && "border-r border-bg-2",
            )}
            style={{
              width: `${(s.value / total) * 100}%`,
              background: `linear-gradient(180deg, ${s.color}, ${s.color}DD)`,
              boxShadow: `inset 0 1px 0 ${s.color}66`,
            }}
          >
            {s.value > total * 0.06 ? fmt(s.value) : ""}
          </div>
        ))}
      </div>
      {legendBelow && (
        <div className="mt-3.5 flex flex-wrap gap-4">
          {segments.map((s, i) => (
            <div
              key={i}
              className="flex items-center gap-2 text-[11px] text-text-3"
            >
              <span
                aria-hidden
                className="block h-2.5 w-2.5 rounded-sm"
                style={{
                  background: s.color,
                  boxShadow: `0 0 8px ${s.color}66`,
                }}
              />
              <span className="font-semibold text-text-2">{s.label}</span>
              <span className="font-mono font-bold text-text">
                {fmt(s.value)}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

/* ============================================================================
 * Sparkline
 * ============================================================================ */

interface SparklineProps {
  values: number[];
  color?: string;
  width?: number;
  height?: number;
}

export function Sparkline({
  values,
  color = "#3B82F6",
  width = 64,
  height = 18,
}: SparklineProps) {
  if (!values?.length) return null;
  const min = Math.min(...values);
  const max = Math.max(...values);
  const range = max - min || 1;
  const pts = values
    .map((v, i) => {
      const x = (i / (values.length - 1 || 1)) * (width - 2) + 1;
      const y = height - 1 - ((v - min) / range) * (height - 2);
      return `${x},${y}`;
    })
    .join(" ");
  const last = values[values.length - 1] ?? 0;
  return (
    <svg width={width} height={height} className="block" aria-hidden>
      <polyline
        points={pts}
        fill="none"
        stroke={color}
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle
        cx={width - 1}
        cy={height - 1 - ((last - min) / range) * (height - 2)}
        r="2"
        fill={color}
      />
    </svg>
  );
}

/* ============================================================================
 * Timeline (daily hits → area chart)
 * ============================================================================ */

interface TimelinePoint {
  day: string;
  hits: number;
}

interface TimelineChartProps {
  points: TimelinePoint[];
  width?: number;
  height?: number;
  color?: string;
}

export function TimelineChart({
  points,
  width = 720,
  height = 220,
  color = "#3B82F6",
}: TimelineChartProps) {
  if (points.length === 0) {
    return (
      <p className="text-[13px] italic text-text-3">
        Pas de timeline disponible.
      </p>
    );
  }
  const padL = 40;
  const padR = 16;
  const padT = 16;
  const padB = 30;
  const w = width - padL - padR;
  const h = height - padT - padB;
  const max = Math.max(...points.map((p) => p.hits), 1);
  const x = (i: number) => padL + (i / (points.length - 1 || 1)) * w;
  const y = (v: number) => padT + h - (v / max) * h;
  const path = points
    .map((p, i) => `${i ? "L" : "M"}${x(i)},${y(p.hits)}`)
    .join(" ");
  const area = `${path} L${x(points.length - 1)},${padT + h} L${x(0)},${padT + h} Z`;
  const last = points[points.length - 1]!;
  const labelEvery = Math.max(1, Math.ceil(points.length / 6));
  const niceTicks = (m: number): number[] => {
    if (m <= 5) return [0, 1, 2, 3, 4, 5].filter((t) => t <= m);
    const step = Math.pow(10, Math.floor(Math.log10(m)));
    const ticks: number[] = [];
    for (let t = 0; t <= m; t += step) ticks.push(t);
    if (ticks.length < 4) {
      const half = step / 2;
      const out: number[] = [];
      for (let t = 0; t <= m; t += half) out.push(t);
      return out;
    }
    return ticks;
  };
  const ticks = niceTicks(max);
  return (
    <svg
      width="100%"
      viewBox={`0 0 ${width} ${height}`}
      role="img"
      aria-label={`Timeline ${points.length} jours, max ${max}`}
    >
      <defs>
        <linearGradient id="timeline-area" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={color} stopOpacity="0.4" />
          <stop offset="100%" stopColor={color} stopOpacity="0" />
        </linearGradient>
      </defs>
      {ticks.map((v) => (
        <g key={v}>
          <line
            x1={padL}
            x2={width - padR}
            y1={y(v)}
            y2={y(v)}
            stroke="#EEF2F6"
            strokeWidth="1"
            strokeDasharray="2 4"
          />
          <text
            x={padL - 8}
            y={y(v) + 3}
            textAnchor="end"
            fontSize="9"
            fill="#6E7E94"
            fontFamily="ui-monospace,monospace"
          >
            {v.toLocaleString("fr-FR")}
          </text>
        </g>
      ))}
      <path d={area} fill="url(#timeline-area)" />
      <path
        d={path}
        fill="none"
        stroke={color}
        strokeWidth="2.5"
        strokeLinejoin="round"
      />
      {points.map((p, i) => (
        <g key={i}>
          {(i % labelEvery === 0 || i === points.length - 1) && (
            <text
              x={x(i)}
              y={height - 10}
              textAnchor="middle"
              fontSize="9"
              fill="#7C8CA2"
              fontFamily="ui-monospace,monospace"
            >
              {p.day.slice(5)}
            </text>
          )}
          {i === points.length - 1 && (
            <>
              <circle
                cx={x(i)}
                cy={y(p.hits)}
                r="9"
                fill={color}
                fillOpacity="0.2"
              />
              <circle
                cx={x(i)}
                cy={y(p.hits)}
                r="4"
                fill="#FFFFFF"
                stroke={color}
                strokeWidth="2"
              />
              <text
                x={x(i)}
                y={y(p.hits) - 12}
                textAnchor="middle"
                fontSize="11"
                fontWeight="700"
                fill="#fff"
                fontFamily="ui-monospace,monospace"
              >
                {last.hits.toLocaleString("fr-FR")}
              </text>
            </>
          )}
        </g>
      ))}
    </svg>
  );
}

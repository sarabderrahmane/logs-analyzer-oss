"use client";

/**
 * T-F-42 — StatusDonut : donut 2xx/3xx/4xx/5xx avec drill par code détaillé.
 *
 * Click slice → modal sub-breakdown (200/301/302/304/404/410/500/...).
 * WCAG AA colors via STATUS_COLORS, keyboard nav (focus + Enter/Space).
 */
import { Group } from "@visx/group";
import { Arc, Pie } from "@visx/shape";
import { useId, useState } from "react";

import { STATUS_COLORS, statusColor } from "@/lib/charts/colors";

export interface StatusBuckets {
  /** count par classe (somme des codes 2xx, 3xx...). */
  "2xx": number;
  "3xx": number;
  "4xx": number;
  "5xx": number;
  /** breakdown détaillé : code → count. Optionnel — sinon pas de modal. */
  detail?: Record<number, number>;
}

interface StatusDonutProps {
  width: number;
  height: number;
  buckets: StatusBuckets;
}

const SLICE_LABELS = {
  "2xx": "2xx Success",
  "3xx": "3xx Redirect",
  "4xx": "4xx Client error",
  "5xx": "5xx Server error",
} as const;

type SliceKey = keyof typeof SLICE_LABELS;

export function StatusDonut({ width, height, buckets }: StatusDonutProps) {
  const [selected, setSelected] = useState<SliceKey | null>(null);
  const titleId = useId();

  const total =
    buckets["2xx"] + buckets["3xx"] + buckets["4xx"] + buckets["5xx"];
  const data: { key: SliceKey; value: number; color: string }[] = (
    ["2xx", "3xx", "4xx", "5xx"] as SliceKey[]
  ).map((k) => ({
    key: k,
    value: buckets[k],
    color: STATUS_COLORS[k],
  }));

  const radius = Math.min(width, height) / 2 - 8;
  const thickness = radius * 0.32;
  const innerRadius = radius - thickness;

  return (
    <div className="relative">
      <svg
        width={width}
        height={height}
        role="img"
        aria-labelledby={titleId}
      >
        <title id={titleId}>
          Distribution des codes status, total {total} hits
        </title>
        <Group top={height / 2} left={width / 2}>
          <Pie
            data={data}
            pieValue={(d) => d.value}
            outerRadius={radius}
            innerRadius={innerRadius}
            padAngle={0.01}
            cornerRadius={3}
          >
            {(pie) =>
              pie.arcs.map((arc) => {
                const isSelected = selected === arc.data.key;
                return (
                  <g
                    key={arc.data.key}
                    role="button"
                    tabIndex={0}
                    aria-label={`${SLICE_LABELS[arc.data.key]} : ${arc.data.value} hits`}
                    onClick={() => setSelected(arc.data.key)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        setSelected(arc.data.key);
                      }
                    }}
                    className="cursor-pointer focus:outline-none"
                    style={{
                      transform: isSelected ? "scale(1.04)" : "scale(1)",
                      transformOrigin: "0 0",
                      transition: "transform 0.15s",
                    }}
                  >
                    <Arc
                      data={arc.data}
                      innerRadius={innerRadius}
                      outerRadius={radius}
                      startAngle={arc.startAngle}
                      endAngle={arc.endAngle}
                      padAngle={0.01}
                      cornerRadius={3}
                      fill={arc.data.color}
                      stroke="#FFFFFF"
                      strokeWidth={isSelected ? 2 : 1}
                    />
                  </g>
                );
              })
            }
          </Pie>
          <text
            textAnchor="middle"
            fontSize={Math.max(14, radius * 0.32)}
            fontWeight="700"
            fill="#101828"
            fontFamily="ui-monospace,monospace"
            y={4}
          >
            {total.toLocaleString("fr-FR")}
          </text>
          <text
            textAnchor="middle"
            fontSize={Math.max(10, radius * 0.13)}
            fill="#7C8CA2"
            y={radius * 0.32}
          >
            hits total
          </text>
        </Group>
      </svg>

      <div className="mt-3 flex flex-wrap gap-3 text-[11px]">
        {data.map((d) => (
          <button
            key={d.key}
            type="button"
            onClick={() => setSelected(d.key)}
            className="flex items-center gap-1.5 rounded px-2 py-1 hover:bg-line focus:outline-none focus-visible:ring-2 focus-visible:ring-blue"
          >
            <span
              aria-hidden
              className="block h-2.5 w-2.5 rounded-sm"
              style={{ background: d.color }}
            />
            <span className="font-semibold text-text-2">
              {SLICE_LABELS[d.key]}
            </span>
            <span className="font-mono font-bold text-text">
              {d.value.toLocaleString("fr-FR")}
            </span>
          </button>
        ))}
      </div>

      {selected && buckets.detail && (
        <StatusDetailModal
          slice={selected}
          detail={buckets.detail}
          onClose={() => setSelected(null)}
        />
      )}
    </div>
  );
}

function StatusDetailModal({
  slice,
  detail,
  onClose,
}: {
  slice: SliceKey;
  detail: Record<number, number>;
  onClose: () => void;
}) {
  const min = parseInt(slice[0]!, 10) * 100;
  const max = min + 100;
  const codes = Object.entries(detail)
    .map(([k, v]) => [parseInt(k, 10), v] as const)
    .filter(([code]) => code >= min && code < max)
    .sort((a, b) => b[1] - a[1]);
  const total = codes.reduce((s, [, v]) => s + v, 0) || 1;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`Détails ${SLICE_LABELS[slice]}`}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
      onClick={onClose}
      onKeyDown={(e) => {
        if (e.key === "Escape") onClose();
      }}
    >
      <div
        className="w-full max-w-md rounded-md border border-line bg-bg-2 p-5"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-[15px] font-bold text-text">
            {SLICE_LABELS[slice]}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Fermer"
            className="rounded px-2 py-1 text-text-3 hover:bg-line"
          >
            ✕
          </button>
        </div>
        {codes.length === 0 ? (
          <p className="text-[13px] text-text-3">
            Pas de breakdown détaillé disponible.
          </p>
        ) : (
          <ul className="flex flex-col gap-2">
            {codes.map(([code, value]) => {
              const pct = (value / total) * 100;
              return (
                <li key={code} className="grid grid-cols-[60px_1fr_70px] items-center gap-3">
                  <span
                    className="font-mono text-[13px] font-bold"
                    style={{ color: statusColor(code) }}
                  >
                    {code}
                  </span>
                  <div className="relative h-2 overflow-hidden rounded bg-bg-3">
                    <div
                      className="absolute inset-y-0 left-0"
                      style={{
                        width: `${pct}%`,
                        background: statusColor(code),
                      }}
                    />
                  </div>
                  <span className="text-right font-mono text-[12px] text-text">
                    {value.toLocaleString("fr-FR")}
                  </span>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </div>
  );
}

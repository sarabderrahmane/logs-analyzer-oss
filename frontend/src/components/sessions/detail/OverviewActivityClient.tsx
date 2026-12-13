"use client";

/**
 * Vue d'ensemble — cartes « Activité des bots » + « Codes de réponse »,
 * version interactive (standard marché : OnCrawl / GSC / Semrush).
 *
 * - Courbe : crosshair vertical + point + tooltip (date, hits) qui suit la
 *   souris ; navigation clavier possible via focus + flèches.
 * - Donut : survol d'un segment ou de sa ligne de légende → segment mis en
 *   avant + tooltip (libellé, %, hits réels).
 */

import Link from "next/link";
import { useRef, useState } from "react";

import { HoverTipBox as TipBox } from "@/components/charts/HoverTipBox";
import { type TimelineRow } from "@/lib/api";

const W = 640;
const H = 170;

export interface StatusSlice {
  key: string;
  label: string;
  color: string;
  pct: number;
  hits: number;
}

const longDay = (iso: string) =>
  new Date(iso).toLocaleDateString("fr-FR", {
    weekday: "short",
    day: "numeric",
    month: "short",
    year: "numeric",
  });

const shortDay = (iso: string) =>
  new Date(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "short" });

function buildPaths(timeline: TimelineRow[]) {
  const pts = timeline.filter((t) => Number.isFinite(t.hits));
  if (pts.length < 2) return null;
  const max = Math.max(...pts.map((t) => t.hits)) || 1;
  const coords = pts.map((t, i) => ({
    x: (i / (pts.length - 1)) * W,
    y: H - 6 - (t.hits / max) * (H - 20),
    ...t,
  }));
  const line = `M${coords.map((c) => `${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(" L")}`;
  const area = `${line} L${W},${H} L0,${H} Z`;
  return { coords, line, area };
}

function ActivityChart({ timeline }: { timeline: TimelineRow[] }) {
  const built = buildPaths(timeline);
  const wrapRef = useRef<HTMLDivElement>(null);
  const [idx, setIdx] = useState<number | null>(null);

  if (!built) {
    return (
      <div className="py-10 text-center text-[12px] text-text-5">
        Pas assez de jours pour tracer l&apos;activité.
      </div>
    );
  }
  const { coords, line, area } = built;

  const onMove = (e: React.MouseEvent) => {
    const rect = wrapRef.current?.getBoundingClientRect();
    if (!rect) return;
    const ratio = (e.clientX - rect.left) / rect.width;
    const i = Math.round(ratio * (coords.length - 1));
    setIdx(Math.max(0, Math.min(coords.length - 1, i)));
  };

  const active = idx != null ? coords[idx] : null;
  const rect = wrapRef.current?.getBoundingClientRect();
  const px = active && rect ? (active.x / W) * rect.width : 0;
  const py = active && rect ? (active.y / H) * 185 : 0;

  const axis =
    coords.length >= 4
      ? [coords[0], coords[Math.floor(coords.length / 3)], coords[Math.floor((2 * coords.length) / 3)], coords[coords.length - 1]]
      : coords;

  return (
    <>
      <div
        ref={wrapRef}
        onMouseMove={onMove}
        onMouseLeave={() => setIdx(null)}
        role="img"
        aria-label="Hits de bots vérifiés par jour — survolez pour le détail"
        tabIndex={0}
        onKeyDown={(e) => {
          if (e.key === "ArrowRight")
            setIdx((v) => Math.min((v ?? 0) + 1, coords.length - 1));
          if (e.key === "ArrowLeft") setIdx((v) => Math.max((v ?? 1) - 1, 0));
          if (e.key === "Escape") setIdx(null);
        }}
        className="relative cursor-crosshair focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue/40"
      >
        <svg
          viewBox={`0 0 ${W} ${H}`}
          preserveAspectRatio="none"
          className="block h-[185px] w-full"
        >
          {[42, 84, 126].map((y) => (
            <line key={y} x1="0" y1={y} x2={W} y2={y} stroke="#EEF2F6" strokeWidth="1" />
          ))}
          <path d={area} fill="rgba(46,92,230,0.10)" />
          <path d={line} fill="none" stroke="var(--color-blue)" strokeWidth="1.4" />
          {active && (
            <line
              x1={active.x}
              y1="0"
              x2={active.x}
              y2={H}
              stroke="#98A2B3"
              strokeWidth="1"
              strokeDasharray="3 3"
              vectorEffect="non-scaling-stroke"
            />
          )}
        </svg>
        {active && (
          <>
            <span
              aria-hidden
              className="pointer-events-none absolute h-2 w-2 rounded-full border-2 border-white bg-blue shadow"
              style={{ left: px - 4, top: py - 4 }}
            />
            <TipBox x={px} y={py - 6}>
              <span className="text-text-3">{longDay(active.day)}</span>{" "}
              <span className="ui-mono font-semibold text-text">
                {active.hits.toLocaleString("fr-FR")} hits
              </span>
            </TipBox>
          </>
        )}
      </div>
      <div className="ui-mono mt-1.5 flex justify-between text-[10px] text-text-5">
        {axis.map((d) => (
          <span key={d.day}>{shortDay(d.day)}</span>
        ))}
      </div>
    </>
  );
}

function StatusDonutCard({
  slices,
  sessionId,
  pct4xx,
}: {
  slices: StatusSlice[];
  sessionId: string;
  pct4xx: number;
}) {
  const [hover, setHover] = useState<string | null>(null);
  const r = 54;
  const c = 2 * Math.PI * r;
  let offset = 0;
  const segs = slices.map((s) => {
    const len = (s.pct / 100) * c;
    const seg = { ...s, dasharray: `${len} ${c - len}`, dashoffset: -offset };
    offset += len;
    return seg;
  });
  const active = slices.find((s) => s.key === hover) ?? null;
  const main = slices.find((s) => s.key === "2xx");

  return (
    <div className="rounded-[10px] border border-line bg-bg-2 p-4">
      <div className="mb-2.5 text-[13px] font-bold text-text">Codes de réponse</div>
      <div className="relative flex items-center gap-4">
        <svg viewBox="0 0 140 140" width="128" height="128" className="shrink-0">
          <g transform="rotate(-90 70 70)">
            {segs.map((s) => (
              <circle
                key={s.key}
                cx="70"
                cy="70"
                r={r}
                fill="none"
                stroke={s.color}
                strokeWidth={hover === s.key ? 21 : 17}
                strokeDasharray={s.dasharray}
                strokeDashoffset={s.dashoffset}
                opacity={hover && hover !== s.key ? 0.35 : 1}
                onMouseEnter={() => setHover(s.key)}
                onMouseLeave={() => setHover(null)}
                style={{ transition: "stroke-width 0.1s, opacity 0.1s", cursor: "pointer" }}
              />
            ))}
          </g>
          <text
            x="70"
            y="67"
            textAnchor="middle"
            className="ui-mono"
            style={{ fontSize: 22, fontWeight: 600, fill: "#101828" }}
          >
            {active ? `${Math.round(active.pct)} %` : `${Math.round(main?.pct ?? 0)} %`}
          </text>
          <text x="70" y="85" textAnchor="middle" style={{ fontSize: 10, fill: "#8A97A8" }}>
            {active ? active.label : "en 200"}
          </text>
        </svg>
        <div className="flex flex-1 flex-col gap-[7px]">
          {slices.map((s) => (
            <div
              key={s.key}
              onMouseEnter={() => setHover(s.key)}
              onMouseLeave={() => setHover(null)}
              className="-mx-1 flex cursor-pointer items-center gap-2 rounded-[5px] px-1 py-0.5 text-[12px] transition hover:bg-[#F6F8FB]"
            >
              <span
                aria-hidden
                className="h-2 w-2 shrink-0 rounded-[2px]"
                style={{ background: s.color }}
              />
              <span className="flex-1 text-text-2">{s.label}</span>
              <span className="ui-mono font-semibold text-text">
                {Math.round(s.pct)} %
              </span>
            </div>
          ))}
        </div>
        {active && (
          <TipBox x={64} y={20}>
            <span className="text-text-3">{active.label}</span>{" "}
            <span className="ui-mono font-semibold text-text">
              {Math.round(active.pct)} % · {active.hits.toLocaleString("fr-FR")} hits
            </span>
          </TipBox>
        )}
      </div>
      <div className="mt-3 border-t border-[#EEF2F6] pt-3 text-[11.5px] text-text-3 [text-wrap:pretty]">
        {Math.round(pct4xx)} % d&apos;erreurs 4xx —{" "}
        <Link href={`/sessions/${sessionId}/waste`} className="cursor-pointer">
          analyser le gaspillage
        </Link>
      </div>
    </div>
  );
}

export function OverviewActivityClient({
  timeline,
  slices,
  sessionId,
}: {
  timeline: TimelineRow[];
  slices: StatusSlice[];
  sessionId: string;
}) {
  const pct4xx = slices.find((s) => s.key === "4xx")?.pct ?? 0;
  return (
    <div className="mb-3.5 grid gap-3.5 lg:grid-cols-[minmax(0,1fr)_320px]">
      <div className="rounded-[10px] border border-line bg-bg-2 p-4">
        <div className="mb-3 flex items-center justify-between">
          <div className="text-[13px] font-bold text-text">
            Activité des bots — période de la session
          </div>
          <span className="text-[11px] text-text-5">hits bots vérifiés / jour</span>
        </div>
        <ActivityChart timeline={timeline} />
      </div>
      <StatusDonutCard slices={slices} sessionId={sessionId} pct4xx={pct4xx} />
    </div>
  );
}

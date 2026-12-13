"use client";

/**
 * T-F-20 — Donut Smartphone vs Desktop Googlebot.
 *
 * Indicateur santé Mobile-First Indexing : si Desktop > 20% des hits HTML
 * Googlebot, c'est un mauvais signe en 2026 (Mobile-First est la règle
 * depuis 2023 pour la plupart des sites).
 */

import { ErrorState, KpiCard, Skeleton } from "@/components/ui";
import { useMobileFirst } from "@/hooks/queries/useMobileFirst";

const SIZE = 180;
const STROKE = 26;

function Donut({
  mobilePct,
  desktopPct,
}: {
  mobilePct: number;
  desktopPct: number;
}) {
  const r = SIZE / 2 - STROKE / 2;
  const c = 2 * Math.PI * r;
  const mobileLen = (mobilePct / 100) * c;
  const desktopOffset = -mobileLen;
  return (
    <svg
      width={SIZE}
      height={SIZE}
      viewBox={`0 0 ${SIZE} ${SIZE}`}
      role="img"
      aria-label={`Mobile ${mobilePct.toFixed(1)}% Desktop ${desktopPct.toFixed(1)}%`}
    >
      <circle
        cx={SIZE / 2}
        cy={SIZE / 2}
        r={r}
        fill="none"
        stroke="var(--color-line)"
        strokeWidth={STROKE}
      />
      <circle
        cx={SIZE / 2}
        cy={SIZE / 2}
        r={r}
        fill="none"
        stroke="var(--color-emerald)"
        strokeWidth={STROKE}
        strokeDasharray={`${mobileLen} ${c - mobileLen}`}
        strokeDashoffset={c / 4}
        transform={`rotate(-90 ${SIZE / 2} ${SIZE / 2})`}
        strokeLinecap="butt"
      />
      <circle
        cx={SIZE / 2}
        cy={SIZE / 2}
        r={r}
        fill="none"
        stroke="var(--color-amber)"
        strokeWidth={STROKE}
        strokeDasharray={`${(desktopPct / 100) * c} ${c}`}
        strokeDashoffset={c / 4 + desktopOffset}
        transform={`rotate(-90 ${SIZE / 2} ${SIZE / 2})`}
      />
      <text
        x={SIZE / 2}
        y={SIZE / 2 - 6}
        textAnchor="middle"
        className="fill-white text-[28px] font-bold"
      >
        {mobilePct.toFixed(0)}%
      </text>
      <text
        x={SIZE / 2}
        y={SIZE / 2 + 14}
        textAnchor="middle"
        className="fill-text-3 text-[10px] uppercase tracking-[0.18em]"
      >
        Mobile
      </text>
    </svg>
  );
}

export interface MobileFirstChartProps {
  sessionId: string;
}

export function MobileFirstChart({ sessionId }: MobileFirstChartProps) {
  const { data, isLoading, error } = useMobileFirst(sessionId);

  if (error) {
    return <ErrorState title="Impossible de charger le ratio mobile/desktop" />;
  }
  if (isLoading || !data) {
    return <Skeleton className="h-[280px] w-full" />;
  }

  const desktopAlert = data.desktop_pct > 20;

  return (
    <div className="flex flex-col gap-4">
      {desktopAlert && (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-md border border-amber/40 bg-amber/5 p-3 text-[12px] text-amber"
        >
          <span aria-hidden className="text-[16px]">
            !
          </span>
          <span>
            <strong className="font-bold">Attention</strong> — Desktop &gt; 20%
            ({data.desktop_pct.toFixed(1)}%). Indique un retard sur le passage
            au Mobile-First Indexing.
          </span>
        </div>
      )}
      <div className="grid grid-cols-1 gap-5 md:grid-cols-[180px_1fr]">
        <div className="flex items-center justify-center">
          <Donut
            mobilePct={data.mobile_pct}
            desktopPct={data.desktop_pct}
          />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <KpiCard
            label="Mobile (Smartphone)"
            value={data.mobile_hits.toLocaleString("fr-FR")}
            sublabel={`${data.mobile_pct.toFixed(1)}%`}
          />
          <KpiCard
            label="Desktop"
            value={data.desktop_hits.toLocaleString("fr-FR")}
            sublabel={`${data.desktop_pct.toFixed(1)}%`}
            tone={desktopAlert ? "warning" : undefined}
          />
          <KpiCard
            label="Total HTML hits"
            value={data.total_html_hits.toLocaleString("fr-FR")}
          />
        </div>
      </div>
    </div>
  );
}

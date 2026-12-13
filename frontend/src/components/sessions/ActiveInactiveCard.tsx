"use client";

/**
 * EXT-C — Card "Active vs Inactive" : ratio pages actives SEO (avec referer
 * Google/Bing/DDG) vs Inactives (juste vues par bots).
 *
 * Mini donut + 2 KPIs. Empty state propre si endpoint pas encore dispo.
 */
import { useActivePagesRatio } from "@/hooks/queries/useActivePages";
import type { SegmentBackendParams } from "@/lib/segments";

interface Props {
  sessionId: string;
  segmentParams?: SegmentBackendParams;
}

function MiniDonut({ pct, size = 110 }: { pct: number; size?: number }) {
  const r = size / 2 - 8;
  const c = 2 * Math.PI * r;
  const off = c * (1 - pct / 100);
  return (
    <svg
      width={size}
      height={size}
      viewBox={`0 0 ${size} ${size}`}
      role="img"
      aria-label={`${pct.toFixed(1)}% pages actives`}
    >
      <circle
        cx={size / 2}
        cy={size / 2}
        r={r}
        fill="none"
        stroke="#EEF2F6"
        strokeWidth={10}
      />
      <circle
        cx={size / 2}
        cy={size / 2}
        r={r}
        fill="none"
        stroke="#10B981"
        strokeWidth={10}
        strokeLinecap="round"
        strokeDasharray={c}
        strokeDashoffset={off}
        transform={`rotate(-90 ${size / 2} ${size / 2})`}
      />
      <text
        x={size / 2}
        y={size / 2 + 5}
        textAnchor="middle"
        fontSize="20"
        fontWeight="700"
        fill="#F1F5F9"
        fontFamily="ui-monospace,monospace"
      >
        {Math.round(pct)}%
      </text>
    </svg>
  );
}

export function ActiveInactiveCard({ sessionId, segmentParams = {} }: Props) {
  const { data, isLoading } = useActivePagesRatio(sessionId, { segmentParams });

  if (isLoading) {
    return (
      <div className="rounded-md border border-line bg-bg-2 p-4 text-[12px] italic text-text-3">
        Chargement…
      </div>
    );
  }
  if (!data || data.unavailable) {
    return (
      <div className="rounded-md border border-line bg-bg-2 p-4">
        <div className="text-[11px] font-semibold uppercase tracking-[0.14em] text-text-5">
          Pages actives vs inactives
        </div>
        <p className="mt-2 text-[12px] text-text-3">
          Disponible dès la livraison Phase 3 backend (endpoint{" "}
          <code>/active-pages</code>).
        </p>
      </div>
    );
  }

  return (
    <div className="rounded-md border border-line bg-bg-2 p-4">
      <div className="flex items-start justify-between gap-4">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-[0.14em] text-text-5">
            Pages actives SEO
          </div>
          <div className="mt-2 grid grid-cols-2 gap-3">
            <div>
              <div className="text-[10px] uppercase tracking-wider text-text-4">
                Actives
              </div>
              <div className="mt-0.5 font-mono text-[18px] font-bold text-emerald">
                {data.active.toLocaleString("fr-FR")}
              </div>
              <div className="text-[10px] text-text-4">
                avec referer Google/Bing/DDG
              </div>
            </div>
            <div>
              <div className="text-[10px] uppercase tracking-wider text-text-4">
                Inactives
              </div>
              <div className="mt-0.5 font-mono text-[18px] font-bold text-amber">
                {data.inactive.toLocaleString("fr-FR")}
              </div>
              <div className="text-[10px] text-text-4">
                jamais cliquées en SERP
              </div>
            </div>
          </div>
        </div>
        <MiniDonut pct={data.active_pct} />
      </div>
    </div>
  );
}

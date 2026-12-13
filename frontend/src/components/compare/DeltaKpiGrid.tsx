"use client";

/**
 * T-F-49 — Grille KPIs avec deltas colorés contextuellement.
 *
 * Chaque KPI a une polarité :
 *  - "positive" : up = bon (vert), down = mauvais (rouge)   ex: googlebot_hits
 *  - "negative" : up = mauvais (rouge), down = bon (vert)   ex: 5xx_count
 *  - "neutral"  : pas de couleur sémantique                  ex: total_hits
 */
import { cn } from "@/lib/cn";
import type {
  CompareSessionSide,
  DeltaValue,
} from "@/hooks/queries/useCompare";

type Polarity = "positive" | "negative" | "neutral";

interface KpiDef {
  key: string;
  label: string;
  polarity: Polarity;
  format?: (n: number) => string;
}

const DEFAULT_KPIS: KpiDef[] = [
  { key: "total_hits", label: "Hits totaux", polarity: "neutral" },
  { key: "googlebot_hits", label: "Googlebot hits", polarity: "positive" },
  { key: "ai_bot_hits", label: "IA bots hits", polarity: "neutral" },
  { key: "spoofed_hits", label: "Hits spoofés", polarity: "negative" },
  { key: "5xx_count", label: "Réponses 5xx", polarity: "negative" },
  { key: "4xx_count", label: "Réponses 4xx", polarity: "negative" },
  {
    key: "p95_ttfb_ms",
    label: "TTFB p95",
    polarity: "negative",
    format: (n) => `${Math.round(n)} ms`,
  },
  {
    key: "ratio_search_ai",
    label: "Ratio Search/IA",
    polarity: "neutral",
    format: (n) => n.toFixed(2),
  },
];

interface Props {
  a: CompareSessionSide;
  b: CompareSessionSide;
  deltas: Record<string, DeltaValue>;
  kpis?: KpiDef[];
}

function formatNumber(n: number): string {
  return n.toLocaleString("fr-FR");
}

function colorClass(direction: DeltaValue["direction"], polarity: Polarity) {
  if (polarity === "neutral" || direction === "flat") return "text-text-2";
  const good = polarity === "positive" ? "up" : "down";
  return direction === good ? "text-emerald" : "text-red";
}

export function DeltaKpiGrid({ a, b, deltas, kpis = DEFAULT_KPIS }: Props) {
  const present = kpis.filter(
    (k) => k.key in a.kpis || k.key in b.kpis,
  );
  if (present.length === 0) {
    return (
      <p className="text-[12px] text-text-3">
        Pas de KPIs comparables retournés par le backend.
      </p>
    );
  }
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
      {present.map((kpi) => {
        const valA = a.kpis[kpi.key];
        const valB = b.kpis[kpi.key];
        const delta = deltas[kpi.key];
        const fmt = kpi.format ?? formatNumber;
        return (
          <div
            key={kpi.key}
            className="rounded-md border border-line bg-bg-2 p-3"
          >
            <div className="text-[10px] uppercase tracking-wider text-text-4">
              {kpi.label}
            </div>
            <div className="mt-2 grid grid-cols-2 gap-2 text-[11px]">
              <div>
                <div className="text-text-4">A</div>
                <div className="font-mono text-[14px] font-bold text-text">
                  {valA !== undefined ? fmt(valA) : "—"}
                </div>
              </div>
              <div>
                <div className="text-text-4">B</div>
                <div className="font-mono text-[14px] font-bold text-text">
                  {valB !== undefined ? fmt(valB) : "—"}
                </div>
              </div>
            </div>
            {delta && (
              <div
                className={cn(
                  "mt-2 font-mono text-[12px] font-bold",
                  colorClass(delta.direction, kpi.polarity),
                )}
              >
                {delta.direction === "up" && "▲ "}
                {delta.direction === "down" && "▼ "}
                {delta.percent !== null
                  ? `${delta.percent > 0 ? "+" : ""}${delta.percent.toFixed(1)}%`
                  : `${delta.absolute >= 0 ? "+" : ""}${delta.absolute}`}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}

export type { KpiDef };
export { DEFAULT_KPIS };

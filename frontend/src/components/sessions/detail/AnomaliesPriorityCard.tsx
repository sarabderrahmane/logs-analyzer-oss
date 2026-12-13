"use client";

/**
 * Vue d'ensemble — carte « Anomalies prioritaires » (design Claude Design).
 * Top 3 des insights réels triés par sévérité (moteur d'insights).
 */

import Link from "next/link";

import {
  useInsights,
  type Insight,
  type InsightSeverity,
} from "@/hooks/queries/useInsights";

const RANK: Record<InsightSeverity, number> = {
  critical: 0,
  major: 1,
  minor: 2,
  info: 3,
};

const SEVERITY_UI: Record<
  InsightSeverity,
  { label: string; row: string; badge: string }
> = {
  critical: {
    label: "CRITIQUE",
    row: "border-[#F4D7D3] bg-[#FDF6F5]",
    badge: "bg-[#FDECEA] text-red",
  },
  major: {
    label: "MAJEUR",
    row: "border-[#F0E2C6] bg-[#FDFAF2]",
    badge: "bg-[#FBF1DF] text-amber",
  },
  minor: {
    label: "MINEUR",
    row: "border-line bg-bg-3",
    badge: "bg-[#EEF2F6] text-text-3",
  },
  info: {
    label: "INFO",
    row: "border-line bg-bg-3",
    badge: "bg-[#E9EEF9] text-blue",
  },
};

export function AnomaliesPriorityCard({ sessionId }: { sessionId: string }) {
  const { data, isLoading } = useInsights(sessionId);
  const items: Insight[] = (data?.items ?? [])
    .filter((i) => i.status !== "resolved" && i.status !== "ignored")
    .sort((a, b) => RANK[a.severity] - RANK[b.severity])
    .slice(0, 3);

  return (
    <div className="rounded-[10px] border border-line bg-bg-2 p-4">
      <div className="mb-2.5 flex items-center justify-between">
        <div className="text-[13px] font-bold text-text">Anomalies prioritaires</div>
        <Link
          href={`/sessions/${sessionId}/insights`}
          className="whitespace-nowrap text-[11.5px] font-semibold"
        >
          Tout voir →
        </Link>
      </div>
      <div className="flex flex-col gap-2">
        {isLoading && (
          <div className="py-6 text-center text-[12px] text-text-5">Chargement…</div>
        )}
        {!isLoading && items.length === 0 && (
          <div className="py-6 text-center text-[12px] text-text-5">
            Aucune anomalie ouverte — rien à signaler.
          </div>
        )}
        {items.map((it) => {
          const ui = SEVERITY_UI[it.severity];
          return (
            <div
              key={it.id}
              className={`flex items-start gap-2.5 rounded-lg border p-2.5 ${ui.row}`}
            >
              <span
                className={`shrink-0 rounded-[5px] px-[7px] py-0.5 text-[9.5px] font-bold tracking-[0.05em] ${ui.badge}`}
              >
                {ui.label}
              </span>
              <div className="min-w-0">
                <div className="text-[12.5px] font-semibold text-text">{it.title}</div>
                <div className="mt-px text-[11.5px] text-text-3">{it.summary}</div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

"use client";

/**
 * Rapport client — section « Plan d'action priorisé » (design Claude Design).
 * Dérivée des insights réels : sévérité critique → P1, majeure → P2,
 * mineure → P3 ; l'action recommandée vient de l'evidence du moteur.
 */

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

const PRIORITY: Record<InsightSeverity, { label: string; cls: string }> = {
  critical: { label: "P1", cls: "text-red" },
  major: { label: "P2", cls: "text-amber" },
  minor: { label: "P3", cls: "text-text-3" },
  info: { label: "P3", cls: "text-text-3" },
};

function actionOf(insight: Insight): string {
  const value = insight.evidence?.recommended_actions;
  if (Array.isArray(value) && typeof value[0] === "string") return value[0];
  return insight.title;
}

export function ReportPlanSection({ sessionId }: { sessionId: string }) {
  const { data } = useInsights(sessionId);
  const items = (data?.items ?? [])
    .filter((i) => i.status !== "resolved" && i.status !== "ignored")
    .sort((a, b) => RANK[a.severity] - RANK[b.severity])
    .slice(0, 4);

  if (items.length === 0) {
    return (
      <div className="mb-[26px] text-[12.5px] text-text-3">
        Aucune anomalie ouverte — pas d&apos;action prioritaire détectée sur la
        période.
      </div>
    );
  }

  return (
    <div className="mb-[26px] flex flex-col gap-1.5">
      {items.map((it) => {
        const p = PRIORITY[it.severity];
        return (
          <div
            key={it.id}
            className="grid grid-cols-[34px_1fr] items-baseline gap-2.5 text-[12.5px]"
          >
            <span className={`font-bold ${p.cls}`}>{p.label}</span>
            <span className="text-text-2">{actionOf(it)}</span>
          </div>
        );
      })}
    </div>
  );
}

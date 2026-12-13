"use client";

/**
 * T-F-44 — Liste d'insights / anomalies. Card par insight + filtres
 * severity / pattern.
 */
import Link from "next/link";
import { useMemo, useState } from "react";

import {
  useInsights,
  type Insight,
  type InsightSeverity,
} from "@/hooks/queries/useInsights";
import { cn } from "@/lib/cn";

interface Props {
  sessionId: string;
}

const SEVERITY_RANK: Record<InsightSeverity, number> = {
  critical: 0,
  major: 1,
  minor: 2,
  info: 3,
};

const SEVERITY_BADGE: Record<InsightSeverity, string> = {
  critical: "bg-red/20 text-red border-red/40",
  major: "bg-amber/20 text-amber border-amber/40",
  minor: "bg-blue/20 text-blue border-blue/40",
  info: "bg-line/70 text-text-3 border-line",
};

const SEVERITY_LABEL: Record<InsightSeverity, string> = {
  critical: "Critique",
  major: "Majeur",
  minor: "Mineur",
  info: "Info",
};

function sampleUrls(
  evidence?: Record<string, unknown>,
): Array<{ url: string; days: number | undefined }> {
  const rows = evidence?.sample_urls ?? evidence?.sample_pages;
  if (!Array.isArray(rows)) return [];
  return rows
    .flatMap((row) => {
      if (!row || typeof row !== "object") return [];
      const item = row as Record<string, unknown>;
      const url = item.url_path ?? item.page_url ?? item.url;
      if (typeof url !== "string") return [];
      return [
        {
          url,
          days:
            typeof item.days_silent === "number" ? item.days_silent : undefined,
        },
      ];
    });
}

function stringList(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  return value.filter((item): item is string => typeof item === "string");
}

function InsightCard({
  insight,
  sessionId,
}: {
  insight: Insight;
  sessionId: string;
}) {
  const detectedAt = insight.created_at ?? insight.detected_at;
  const urls = sampleUrls(insight.evidence);
  const actions = stringList(insight.evidence?.recommended_actions);
  const impact = insight.evidence?.impact;
  const effort = insight.evidence?.effort;
  const isDesindexation = insight.pattern === "desindexation_risk";
  const isGscInsight =
    insight.pattern === "gsc_no_crawl_opportunity" ||
    insight.pattern === "gsc_crawl_waste";
  const isCrawlInsight = insight.pattern === "crawl_quality_waste";

  return (
    <article className="rounded-md border border-line bg-bg-2 p-4">
      <div className="flex flex-wrap items-center gap-2">
        <span
          className={cn(
            "rounded border px-2 py-0.5 text-[10px] font-bold uppercase",
            SEVERITY_BADGE[insight.severity],
          )}
        >
          {SEVERITY_LABEL[insight.severity]}
        </span>
        <span className="font-mono text-[10px] text-text-4">
          {insight.pattern}
        </span>
        {typeof insight.score === "number" && (
          <span className="font-mono text-[10px] text-text-4">
            score {insight.score}
          </span>
        )}
        {typeof impact === "string" && (
          <span className="rounded border border-line px-2 py-0.5 text-[10px] font-semibold text-text-3">
            impact {impact}
          </span>
        )}
        {typeof effort === "string" && (
          <span className="rounded border border-line px-2 py-0.5 text-[10px] font-semibold text-text-3">
            effort {effort}
          </span>
        )}
        {detectedAt && (
          <span className="ml-auto font-mono text-[10px] text-text-4">
            {detectedAt.slice(0, 10)}
          </span>
        )}
      </div>
      <h3 className="mt-2 text-[14px] font-bold text-text">{insight.title}</h3>
      <p className="mt-1 text-[12px] text-text-3">{insight.summary}</p>
      {actions.length > 0 && (
        <ol className="mt-3 list-decimal space-y-1 pl-4 text-[11px] text-text-2">
          {actions.slice(0, 3).map((action) => (
            <li key={action}>{action}</li>
          ))}
        </ol>
      )}
      {urls.length > 0 && (
        <ul className="mt-3 space-y-1 text-[11px] text-text-3">
          {urls.slice(0, 3).map((row) => (
            <li key={row.url} className="flex justify-between gap-3">
              <span className="min-w-0 truncate font-mono text-text-2">
                {row.url}
              </span>
              {typeof row.days === "number" && (
                <span className="shrink-0 font-mono text-text-4">
                  {row.days}j
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
      {(isDesindexation || isGscInsight || isCrawlInsight) && (
        <Link
          href={
            isDesindexation
              ? `/sessions/${sessionId}/neglected/desindexation-risk`
              : isGscInsight
                ? `/sessions/${sessionId}/neglected/gsc`
                : `/sessions/${sessionId}/data/crawlobserver`
          }
          className="mt-3 inline-flex rounded border border-line px-2 py-1 text-[11px] font-semibold text-text-2 hover:border-accent/50 hover:text-text"
        >
          {isDesindexation ? "Voir les URLs" : isGscInsight ? "Voir GSC" : "Voir Crawl"}
        </Link>
      )}
      {insight.evidence && Object.keys(insight.evidence).length > 0 && (
        <details className="mt-2">
          <summary className="cursor-pointer text-[11px] font-semibold text-text-4 hover:text-text">
            Voir les preuves
          </summary>
          <pre className="mt-2 overflow-x-auto rounded bg-bg-3 p-2 font-mono text-[10px] text-text-2">
            {JSON.stringify(insight.evidence, null, 2)}
          </pre>
        </details>
      )}
    </article>
  );
}

export function InsightsClient({ sessionId }: Props) {
  const { data, isLoading } = useInsights(sessionId);
  const [severity, setSeverity] = useState<InsightSeverity | "all">("all");
  const [pattern, setPattern] = useState<string>("all");

  const patterns = useMemo(() => {
    const set = new Set<string>();
    (data?.items ?? []).forEach((i) => set.add(i.pattern));
    return Array.from(set).sort();
  }, [data]);

  const filtered = useMemo(() => {
    if (!data) return [];
    return data.items
      .filter((i) => severity === "all" || i.severity === severity)
      .filter((i) => pattern === "all" || i.pattern === pattern)
      .sort(
        (a, b) =>
          SEVERITY_RANK[a.severity] - SEVERITY_RANK[b.severity] ||
          (b.score ?? 0) - (a.score ?? 0) ||
          a.title.localeCompare(b.title),
      );
  }, [data, severity, pattern]);

  if (isLoading) {
    return <p className="text-[12px] italic text-text-3">Chargement…</p>;
  }
  if (!data || data.unavailable) {
    return (
      <div className="rounded-md border border-line bg-bg-2 p-4 text-[13px] text-text-3">
        Cette analyse sera disponible dès la livraison Phase 3 backend
        (endpoint <code>/insights</code>, moteur de détection d'anomalies).
      </div>
    );
  }
  if (data.total === 0) {
    return (
      <p className="text-[13px] text-text-3">
        Aucune anomalie détectée. Le crawl est sain.
      </p>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <label className="flex items-center gap-2 text-[11px] text-text-3">
          <span>Severity</span>
          <select
            value={severity}
            onChange={(e) => setSeverity(e.target.value as InsightSeverity | "all")}
            className="rounded border border-line bg-bg-2 px-2 py-1 text-[12px] text-text"
          >
            <option value="all">Toutes</option>
            <option value="critical">critical</option>
            <option value="major">major</option>
            <option value="minor">minor</option>
            <option value="info">info</option>
          </select>
        </label>
        <label className="flex items-center gap-2 text-[11px] text-text-3">
          <span>Pattern</span>
          <select
            value={pattern}
            onChange={(e) => setPattern(e.target.value)}
            className="rounded border border-line bg-bg-2 px-2 py-1 text-[12px] text-text"
          >
            <option value="all">Tous</option>
            {patterns.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
        </label>
        <span className="ml-auto font-mono text-[11px] text-text-4">
          {filtered.length} / {data.total} insights
        </span>
      </div>
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        {filtered.map((i) => (
          <InsightCard key={i.id} insight={i} sessionId={sessionId} />
        ))}
      </div>
    </div>
  );
}

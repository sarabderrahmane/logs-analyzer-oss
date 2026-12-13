"use client";

import { useEffect, useMemo, useState } from "react";

import { Button } from "@/components/ui";
import {
  buildPerformanceSummary,
  type EndpointPerformance,
  type PerformanceRecommendation,
} from "@/lib/performance/analysis";
import {
  clearPerformanceMetrics,
  readPerformanceMetrics,
  type PerformanceMetric,
} from "@/lib/performance/metrics";

function formatMs(value: number): string {
  return `${Math.round(value).toLocaleString("fr-FR")} ms`;
}

export function PerformanceDiagnostics() {
  const [metrics, setMetrics] = useState<PerformanceMetric[]>([]);

  useEffect(() => {
    const refresh = () => setMetrics(readPerformanceMetrics());
    refresh();
    window.addEventListener("logs-analyzer:performance-updated", refresh);
    return () =>
      window.removeEventListener("logs-analyzer:performance-updated", refresh);
  }, []);

  const summary = useMemo(() => buildPerformanceSummary(metrics), [metrics]);

  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <MetricCard label="Mesures" value={summary.total.toLocaleString("fr-FR")} />
        <MetricCard label="API calls" value={summary.apiCount.toLocaleString("fr-FR")} />
        <MetricCard label="API p50" value={formatMs(summary.apiP50)} />
        <MetricCard label="API p95" value={formatMs(summary.apiP95)} />
      </div>

      {summary.lcp ? (
        <p className="m-0 rounded-md border border-line bg-bg px-3 py-2 text-[12px] text-text-3">
          Dernier LCP observe :{" "}
          <span className="ui-mono font-semibold text-text">
            {formatMs(summary.lcp.duration_ms)}
          </span>{" "}
          sur <span className="ui-mono">{summary.lcp.path}</span>
        </p>
      ) : null}

      <RecommendationsList items={summary.recommendations} />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <MetricList title="API les plus lentes" items={summary.slowApi} />
        <MetricList title="Long tasks main thread" items={summary.longTasks} />
      </div>

      <EndpointList items={summary.endpoints} />

      <div className="flex justify-end">
        <Button
          type="button"
          variant="subtle"
          size="sm"
          onClick={clearPerformanceMetrics}
        >
          Vider les mesures
        </Button>
      </div>
    </div>
  );
}

const RECOMMENDATION_CLASS = {
  critical: "border-red/40 bg-red/10 text-red",
  warning: "border-amber/40 bg-amber/10 text-amber",
  ok: "border-emerald/40 bg-emerald/10 text-emerald",
};

const RECOMMENDATION_LABEL = {
  critical: "Critique",
  warning: "A surveiller",
  ok: "OK",
};

function RecommendationsList({
  items,
}: {
  items: PerformanceRecommendation[];
}) {
  if (items.length === 0) {
    return (
      <div className="rounded-md border border-emerald/30 bg-emerald/10 px-3 py-2 text-[12px] text-emerald">
        Aucun signal local critique pour l'instant.
      </div>
    );
  }

  return (
    <div className="rounded-md border border-line bg-bg p-3">
      <div className="mb-2 text-[11px] font-bold uppercase tracking-[0.14em] text-text-5">
        Recommandations
      </div>
      <ul className="m-0 flex list-none flex-col gap-2 p-0">
        {items.map((item) => (
          <li
            key={item.id}
            className="rounded-md border border-line bg-bg-2 px-3 py-2"
          >
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`rounded border px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-[0.12em] ${
                  RECOMMENDATION_CLASS[item.severity]
                }`}
              >
                {RECOMMENDATION_LABEL[item.severity]}
              </span>
              <strong className="text-[12px] text-text">{item.title}</strong>
            </div>
            <p className="m-0 mt-1 text-[12px] text-text-3">{item.detail}</p>
            <p className="m-0 mt-1 text-[12px] text-text-2">{item.action}</p>
          </li>
        ))}
      </ul>
    </div>
  );
}

function EndpointList({ items }: { items: EndpointPerformance[] }) {
  return (
    <div className="rounded-md border border-line bg-bg p-3">
      <div className="mb-2 text-[11px] font-bold uppercase tracking-[0.14em] text-text-5">
        Endpoints agregees
      </div>
      {items.length === 0 ? (
        <p className="m-0 text-[12px] text-text-3">Aucun appel API mesure.</p>
      ) : (
        <ul className="m-0 flex list-none flex-col gap-2 p-0">
          {items.map((item) => (
            <li
              key={item.path}
              className="grid grid-cols-[1fr_auto_auto_auto_auto] gap-3 text-[12px]"
            >
              <span className="ui-mono truncate text-text-2">{item.path}</span>
              <span className="ui-mono text-text-4">{item.count}x</span>
              <span className="ui-mono font-bold text-text">
                p95 {formatMs(item.p95_ms)}
              </span>
              {typeof item.avg_server_ms === "number" ? (
                <span className="ui-mono text-text-4">
                  srv {formatMs(item.avg_server_ms)}
                </span>
              ) : null}
              <span className="ui-mono text-text-4">
                max {formatMs(item.max_ms)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function MetricCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md border border-line bg-bg p-3">
      <div className="text-[10px] font-bold uppercase tracking-[0.14em] text-text-5">
        {label}
      </div>
      <div className="ui-mono mt-1 text-[16px] font-bold text-text">
        {value}
      </div>
    </div>
  );
}

function MetricList({
  title,
  items,
}: {
  title: string;
  items: PerformanceMetric[];
}) {
  return (
    <div className="rounded-md border border-line bg-bg p-3">
      <div className="mb-2 text-[11px] font-bold uppercase tracking-[0.14em] text-text-5">
        {title}
      </div>
      {items.length === 0 ? (
        <p className="m-0 text-[12px] text-text-3">Aucune mesure pour l'instant.</p>
      ) : (
        <ul className="m-0 flex list-none flex-col gap-2 p-0">
          {items.map((item) => (
            <li
              key={item.id}
              className="grid grid-cols-[1fr_auto] gap-3 text-[12px]"
            >
              <span className="ui-mono truncate text-text-2">
                {item.path ?? item.name}
                {item.status ? ` - ${item.status}` : ""}
              </span>
              <span className="ui-mono font-bold text-text">
                {formatMs(item.duration_ms)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

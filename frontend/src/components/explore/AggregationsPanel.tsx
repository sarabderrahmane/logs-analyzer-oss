"use client";

import { useMemo } from "react";

import { ErrorState, SectionCard, Skeleton } from "@/components/ui";
import { useSegmentSummary } from "@/hooks/queries/useSegmentSummary";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";

export interface AggregationsPanelProps {
  sessionId: string;
  params: Record<string, unknown>;
}

interface TemplateRow {
  template?: string;
  urls?: number;
  hits?: number;
  avg_ttfb_ms?: number | null;
}

interface StatusBuckets {
  s2xx: number;
  s3xx: number;
  s4xx: number;
  s5xx: number;
  other: number;
}

function fmt(n: number | null | undefined): string {
  if (n == null) return "-";
  return n.toLocaleString("fr-FR");
}

function fmtMs(n: number | null | undefined): string {
  if (n == null) return "-";
  return `${Math.round(n)} ms`;
}

function statusBucketsFromSummary(status: unknown): StatusBuckets {
  const buckets: StatusBuckets = {
    s2xx: 0,
    s3xx: 0,
    s4xx: 0,
    s5xx: 0,
    other: 0,
  };
  if (!status || typeof status !== "object") return buckets;
  const s = status as Record<string, unknown>;
  buckets.s2xx = Number(s.http_2xx ?? 0);
  buckets.s3xx = Number(s.http_3xx ?? 0);
  buckets.s4xx = Number(s.http_4xx ?? 0);
  buckets.s5xx = Number(s.http_5xx ?? 0);
  buckets.other = Number(s.other ?? 0);
  return buckets;
}

function KpiInline({
  label,
  value,
  tone = "default",
}: {
  label: string;
  value: string;
  tone?: "default" | "warn" | "danger";
}) {
  const toneClass =
    tone === "danger"
      ? "text-red"
      : tone === "warn"
        ? "text-amber"
        : "text-text";
  return (
    <div className="flex flex-col gap-0.5">
      <span className="text-[10px] uppercase tracking-[0.12em] text-text-5">
        {label}
      </span>
      <span className={`tabular-nums text-[14px] font-bold ${toneClass}`}>
        {value}
      </span>
    </div>
  );
}

function StatusBar({ buckets }: { buckets: StatusBuckets }) {
  const total =
    buckets.s2xx +
    buckets.s3xx +
    buckets.s4xx +
    buckets.s5xx +
    buckets.other;
  if (total === 0) {
    return (
      <p className="text-[11px] text-text-5">
        Pas de distribution status disponible.
      </p>
    );
  }
  const pct = (n: number) => Math.round((n / total) * 1000) / 10;
  const segments = [
    { label: "2xx", value: buckets.s2xx, color: "bg-emerald" },
    { label: "3xx", value: buckets.s3xx, color: "bg-cyan" },
    { label: "4xx", value: buckets.s4xx, color: "bg-amber" },
    { label: "5xx", value: buckets.s5xx, color: "bg-red" },
    { label: "other", value: buckets.other, color: "bg-text-5" },
  ];
  return (
    <div className="flex flex-col gap-2">
      <div
        className="flex h-2 w-full overflow-hidden rounded-sm bg-line/40"
        role="img"
        aria-label="Distribution des status codes"
      >
        {segments.map((s) =>
          s.value > 0 ? (
            <div
              key={s.label}
              className={s.color}
              style={{ width: `${pct(s.value)}%` }}
              title={`${s.label} : ${fmt(s.value)} (${pct(s.value)}%)`}
            />
          ) : null,
        )}
      </div>
      <div className="grid grid-cols-3 gap-1 text-[10px] tabular-nums text-text-3 sm:grid-cols-5">
        {segments.map((s) => (
          <span key={s.label} className="flex flex-col">
            <span className="text-text-5">{s.label}</span>
            <span className="text-text-2">{fmt(s.value)}</span>
          </span>
        ))}
      </div>
    </div>
  );
}

export function AggregationsPanel({ sessionId, params }: AggregationsPanelProps) {
  const debouncedParams = useDebouncedValue(params, 300);
  const { data: summary, isLoading, isError } = useSegmentSummary(
    sessionId,
    debouncedParams,
  );

  const totalHits = summary?.total_hits;
  const uniqueUrls = summary?.unique_urls;
  const googlebotHits = summary?.googlebot_hits;
  const buckets = useMemo(
    () => statusBucketsFromSummary(summary?.status),
    [summary?.status],
  );
  const topTemplates = useMemo(() => {
    const rows = (summary?.top_templates ?? []) as TemplateRow[];
    return [...rows]
      .sort((a, b) => (b.hits ?? 0) - (a.hits ?? 0))
      .slice(0, 5);
  }, [summary?.top_templates]);

  if (isError) {
    return (
      <SectionCard eyebrow="Aggregations" title="Live aggregations">
        <ErrorState title="Impossible de charger les agregations." />
      </SectionCard>
    );
  }

  if (isLoading) {
    return (
      <SectionCard
        eyebrow="Aggregations"
        title="Live aggregations"
        description="Synthese du segment courant (debounced 300ms)."
      >
        <div className="flex flex-col gap-3" data-testid="aggregations-loading">
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-8 w-full" />
          <Skeleton className="h-32 w-full" />
        </div>
      </SectionCard>
    );
  }

  return (
    <SectionCard
      eyebrow="Aggregations"
      title="Live aggregations"
      description="Synthese du segment courant (debounced 300ms)."
    >
      <div
        className="grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-3 lg:grid-cols-5"
        data-testid="aggregations-kpis"
      >
        <KpiInline label="Total hits" value={fmt(totalHits)} />
        <KpiInline label="URLs uniques" value={fmt(uniqueUrls)} />
        <KpiInline
          label="Googlebot"
          value={fmt(googlebotHits)}
          tone={
            googlebotHits != null && totalHits != null && totalHits > 0
              ? googlebotHits / totalHits < 0.05
                ? "warn"
                : "default"
              : "default"
          }
        />
        <KpiInline label="p50" value={fmtMs(summary?.p50_response_ms)} />
        <KpiInline
          label="p95"
          value={fmtMs(summary?.p95_response_ms)}
          tone={
            summary?.p95_response_ms != null && summary.p95_response_ms > 1500
              ? "danger"
              : summary?.p95_response_ms != null && summary.p95_response_ms > 500
                ? "warn"
                : "default"
          }
        />
      </div>

      <div className="mt-4">
        <h3 className="mb-2 text-[10px] font-bold uppercase tracking-[0.12em] text-text-5">
          Distribution status codes
        </h3>
        <StatusBar buckets={buckets} />
      </div>

      <div className="mt-4">
        <h3 className="mb-2 text-[10px] font-bold uppercase tracking-[0.12em] text-text-5">
          Top 5 templates
        </h3>
        {topTemplates.length === 0 ? (
          <p className="text-[11px] text-text-5">Aucun template detecte.</p>
        ) : (
          <ul
            className="flex flex-col gap-1.5"
            data-testid="aggregations-top-templates"
          >
            {topTemplates.map((t) => (
              <li
                key={t.template ?? "?"}
                className="flex items-center justify-between rounded border border-line/50 bg-bg-3/40 px-2 py-1 text-[11px]"
              >
                <span className="truncate font-mono text-text-2">
                  {t.template ?? "-"}
                </span>
                <span className="ml-3 shrink-0 tabular-nums text-text-3">
                  {fmt(t.hits)} hits - {fmt(t.urls)} URLs
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </SectionCard>
  );
}

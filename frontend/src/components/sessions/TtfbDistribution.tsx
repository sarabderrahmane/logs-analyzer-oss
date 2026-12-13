"use client";

/**
 * T-F-21 — Distribution TTFB par bot family.
 *
 * L'API actuelle retourne un agrégat par bot (avg_ms / p50 / p95 / hits).
 * Pas de buckets fournis — on reconstruit visuellement une représentation
 * par-bot des p50/p95/avg pour chaque bot family.
 */

import { ErrorState, KpiCard, Skeleton } from "@/components/ui";
import { useTtfb } from "@/hooks/queries/useTtfb";
import type { paths } from "@/lib/api-client";

type Row =
  paths["/api/v1/sessions/{session_id}/ttfb"]["get"]["responses"]["200"]["content"]["application/json"][number];

function classify(ms: number | null | undefined): {
  tone: "success" | "warning" | "danger";
  label: string;
} {
  if (ms == null) return { tone: "warning", label: "—" };
  if (ms < 500) return { tone: "success", label: "Bon" };
  if (ms < 1500) return { tone: "warning", label: "À améliorer" };
  return { tone: "danger", label: "Lent" };
}

function BotBar({ row }: { row: Row }) {
  const cls = classify(row.p95_ms);
  const widthPct = Math.min(
    100,
    Math.max(2, ((row.p95_ms ?? 0) / 3000) * 100),
  );
  const toneBg =
    cls.tone === "success"
      ? "bg-emerald"
      : cls.tone === "warning"
        ? "bg-amber"
        : "bg-red";
  return (
    <div className="rounded-md border border-line bg-bg-3 p-3">
      <div className="flex items-baseline justify-between gap-3">
        <span className="font-mono text-[11px] uppercase tracking-[0.12em] text-text-2">
          {row.bot_family}
        </span>
        <span className="text-[10px] text-text-5">
          {row.hits.toLocaleString("fr-FR")} hits
        </span>
      </div>
      <div className="mt-2 h-2 w-full overflow-hidden rounded-sm bg-line/40">
        <div
          className={`h-full ${toneBg}`}
          style={{ width: `${widthPct}%` }}
          aria-hidden
        />
      </div>
      <div className="mt-2 grid grid-cols-3 gap-2 text-[11px] tabular-nums text-text-3">
        <span>
          avg{" "}
          <strong className="text-text">
            {row.avg_ms != null ? `${Math.round(row.avg_ms)}ms` : "—"}
          </strong>
        </span>
        <span>
          p50{" "}
          <strong className="text-text">
            {row.p50_ms != null ? `${Math.round(row.p50_ms)}ms` : "—"}
          </strong>
        </span>
        <span>
          p95{" "}
          <strong className="text-text">
            {row.p95_ms != null ? `${Math.round(row.p95_ms)}ms` : "—"}
          </strong>
        </span>
      </div>
    </div>
  );
}

export interface TtfbDistributionProps {
  sessionId: string;
}

export function TtfbDistribution({ sessionId }: TtfbDistributionProps) {
  const { data, isLoading, error } = useTtfb(sessionId);

  if (error) {
    return <ErrorState title="Impossible de charger les TTFB" />;
  }
  if (isLoading || !data) {
    return <Skeleton className="h-[280px] w-full" />;
  }
  if (data.length === 0) {
    return (
      <p className="rounded-md border border-line bg-bg-2 p-4 text-center text-[12px] text-text-3">
        Aucune donnée TTFB pour cette session.
      </p>
    );
  }

  // Agrégat global (pondéré par hits)
  const total = data.reduce((acc, r) => acc + r.hits, 0);
  const weightedAvg =
    total > 0
      ? data.reduce((acc, r) => acc + (r.avg_ms ?? 0) * r.hits, 0) / total
      : 0;
  const worst = data.reduce<Row | null>(
    (acc, r) => (acc && (acc.p95_ms ?? 0) > (r.p95_ms ?? 0) ? acc : r),
    null,
  );

  return (
    <div className="flex flex-col gap-5">
      <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
        <KpiCard
          label="Avg pondéré"
          value={`${Math.round(weightedAvg)}ms`}
          sublabel={`${total.toLocaleString("fr-FR")} hits`}
        />
        <KpiCard
          label="Pire p95"
          value={
            worst?.p95_ms != null ? `${Math.round(worst.p95_ms)}ms` : "—"
          }
          sublabel={worst?.bot_family ?? ""}
          tone="danger"
        />
        <KpiCard
          label="Bots mesurés"
          value={data.length.toString()}
          tone="info"
        />
      </div>
      <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
        {data
          .slice()
          .sort((a, b) => (b.p95_ms ?? 0) - (a.p95_ms ?? 0))
          .map((row) => (
            <BotBar key={row.bot_family} row={row} />
          ))}
      </div>
    </div>
  );
}

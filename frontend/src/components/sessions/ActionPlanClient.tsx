"use client";

import { useMemo, useState } from "react";

import {
  type Insight,
  type InsightStatus,
  useBulkUpdateInsightStatus,
  useInsights,
  useUpdateInsightStatus,
} from "@/hooks/queries/useInsights";
import { cn } from "@/lib/cn";
import {
  hasSegmentParams,
  segmentParamsToSearchParams,
  type SegmentBackendParams,
} from "@/lib/segments";

interface Props {
  sessionId: string;
  segmentParams?: SegmentBackendParams;
}

const STATUS_LABEL: Record<InsightStatus, string> = {
  todo: "A faire",
  ignored: "Ignore",
  resolved: "Resolu",
};

const STATUS_TONE: Record<InsightStatus, string> = {
  todo: "border-amber/40 bg-amber/10 text-amber",
  ignored: "border-line bg-bg-3 text-text-3",
  resolved: "border-emerald/40 bg-emerald/10 text-emerald",
};

const SEVERITY_WEIGHT: Record<string, number> = {
  critical: 4,
  major: 3,
  minor: 2,
  info: 1,
};

const IMPACT_WEIGHT: Record<string, number> = {
  high: 3,
  medium: 2,
  low: 1,
};

const EFFORT_WEIGHT: Record<string, number> = {
  low: 3,
  medium: 2,
  high: 1,
};

const FILTER_ALL = "all";

function actionsOf(insight: Insight): string[] {
  const value = insight.evidence?.recommended_actions;
  if (!Array.isArray(value)) return [];
  return value.filter((item): item is string => typeof item === "string");
}

function priorityScore(insight: Insight) {
  const impact =
    typeof insight.evidence?.impact === "string" ? insight.evidence.impact : "";
  const effort =
    typeof insight.evidence?.effort === "string" ? insight.evidence.effort : "";
  return (
    (SEVERITY_WEIGHT[insight.severity] ?? 0) * 100 +
    (IMPACT_WEIGHT[impact] ?? 0) * 20 +
    (EFFORT_WEIGHT[effort] ?? 0) * 10 +
    (insight.score ?? 0)
  );
}

function statusOrder(status?: InsightStatus) {
  if (status === "resolved") return 1;
  if (status === "ignored") return 2;
  return 0;
}

function evidenceUrls(value: unknown): string[] {
  if (Array.isArray(value)) return value.flatMap(evidenceUrls);
  if (!value || typeof value !== "object") return [];
  const out: string[] = [];
  for (const [key, child] of Object.entries(value)) {
    if ((key === "url" || key === "url_path") && typeof child === "string") {
      out.push(child);
    } else {
      out.push(...evidenceUrls(child));
    }
  }
  return out;
}

function like(value: string, pattern: string): boolean {
  const expr = `^${pattern.replace(/[.+?^${}()|[\]\\]/g, "\\$&").replace(/%/g, ".*").replace(/_/g, ".")}$`;
  return new RegExp(expr).test(value);
}

function regexTest(pattern: string | number, value: string): boolean {
  try {
    return new RegExp(String(pattern)).test(value);
  } catch {
    return false;
  }
}

function matchesSegment(insight: Insight, segmentParams: SegmentBackendParams) {
  if (!hasSegmentParams(segmentParams)) return true;
  const evidence = insight.evidence ?? {};
  const bot = evidence.bot_family;
  if (
    segmentParams.bot_family &&
    typeof bot === "string" &&
    bot !== segmentParams.bot_family
  ) {
    return false;
  }

  const template = evidence.template;
  if (segmentParams.template && template !== segmentParams.template) return false;
  if (
    segmentParams.template_glob &&
    (typeof template !== "string" ||
      !like(template, String(segmentParams.template_glob)))
  ) {
    return false;
  }
  if (
    segmentParams.template_regex &&
    (typeof template !== "string" ||
      !regexTest(segmentParams.template_regex, template))
  ) {
    return false;
  }

  const urls = evidenceUrls(evidence);
  if (segmentParams.section) {
    const sections = String(segmentParams.section)
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean);
    if (
      !urls.some((url) =>
        sections.some((section) => url.startsWith(`/${section}`)),
      )
    ) {
      return false;
    }
  }
  if (
    segmentParams.url_glob &&
    !urls.some((url) => like(url, String(segmentParams.url_glob)))
  ) {
    return false;
  }
  if (
    segmentParams.url_regex &&
    !urls.some((url) => regexTest(segmentParams.url_regex as string, url))
  ) {
    return false;
  }

  if (segmentParams.status_min || segmentParams.status_max) {
    const statuses = Array.isArray(evidence.statuses)
      ? evidence.statuses
          .map((row) =>
            row && typeof row === "object"
              ? Number((row as Record<string, unknown>).crawl_status)
              : 0,
          )
          .filter((value) => Number.isFinite(value) && value > 0)
      : [];
    if (typeof evidence.hits_5xx === "number") statuses.push(500);
    if (statuses.length > 0) {
      const min = Number(segmentParams.status_min ?? 100);
      const max = Number(segmentParams.status_max ?? 599);
      if (!statuses.some((status) => status >= min && status <= max)) {
        return false;
      }
    }
  }
  return true;
}

function exportHref(
  sessionId: string,
  format: "csv" | "markdown",
  status: string,
  params: SegmentBackendParams,
) {
  const qs = segmentParamsToSearchParams(params);
  qs.set("format", format);
  qs.set("status", status);
  return `/api/v1/sessions/${encodeURIComponent(sessionId)}/action-plan/export?${qs.toString()}`;
}

function ActionItem({
  insight,
  onUpdate,
  pending,
}: {
  insight: Insight;
  onUpdate: (status: InsightStatus, note: string | null) => void;
  pending: boolean;
}) {
  const status = insight.status ?? "todo";
  const [note, setNote] = useState(insight.status_note ?? "");
  const actions = actionsOf(insight);
  const impact =
    typeof insight.evidence?.impact === "string" ? insight.evidence.impact : null;
  const effort =
    typeof insight.evidence?.effort === "string" ? insight.evidence.effort : null;

  return (
    <article className="rounded-md border border-line bg-bg-2 p-4">
      <div className="flex flex-wrap items-center gap-2">
        <span
          className={cn(
            "rounded border px-2 py-0.5 text-[10px] font-bold uppercase",
            STATUS_TONE[status],
          )}
        >
          {STATUS_LABEL[status]}
        </span>
        <span className="font-mono text-[10px] text-text-4">
          {insight.pattern}
        </span>
        <span className="font-mono text-[10px] text-text-4">
          {insight.severity}
        </span>
        {impact && (
          <span className="font-mono text-[10px] text-text-4">
            impact {impact}
          </span>
        )}
        {effort && (
          <span className="font-mono text-[10px] text-text-4">
            effort {effort}
          </span>
        )}
      </div>

      <h3 className="mt-2 text-[14px] font-bold text-text">{insight.title}</h3>
      <p className="mt-1 text-[12px] text-text-3">{insight.summary}</p>

      {actions.length > 0 && (
        <ol className="mt-3 list-decimal space-y-1 pl-4 text-[12px] text-text-2">
          {actions.map((action) => (
            <li key={action}>{action}</li>
          ))}
        </ol>
      )}

      <div className="mt-3 flex flex-wrap gap-2">
        {(["todo", "resolved", "ignored"] as const).map((next) => (
          <button
            key={next}
            type="button"
            disabled={pending || status === next}
            onClick={() => onUpdate(next, note.trim() || null)}
            className={cn(
              "rounded border border-line px-2 py-1 text-[11px] font-semibold text-text-3 hover:text-text disabled:cursor-default disabled:opacity-50",
              status === next && STATUS_TONE[next],
            )}
          >
            {STATUS_LABEL[next]}
          </button>
        ))}
      </div>
      <label className="mt-3 flex flex-col gap-1 text-[11px] text-text-4">
        Note
        <textarea
          value={note}
          onChange={(event) => setNote(event.target.value)}
          rows={2}
          className="resize-y rounded border border-line bg-bg px-2 py-1 text-[12px] text-text-2"
        />
      </label>
      <button
        type="button"
        disabled={pending}
        onClick={() => onUpdate(status, note.trim() || null)}
        className="mt-2 rounded border border-line px-2 py-1 text-[11px] font-semibold text-text-3 hover:text-text disabled:cursor-default disabled:opacity-50"
      >
        Enregistrer la note
      </button>
    </article>
  );
}

export function ActionPlanClient({ sessionId, segmentParams = {} }: Props) {
  const { data, isLoading } = useInsights(sessionId);
  const update = useUpdateInsightStatus(sessionId);
  const bulkUpdate = useBulkUpdateInsightStatus(sessionId);
  const [statusFilter, setStatusFilter] = useState<InsightStatus | typeof FILTER_ALL>(
    FILTER_ALL,
  );
  const [impactFilter, setImpactFilter] = useState<string>(FILTER_ALL);
  const [effortFilter, setEffortFilter] = useState<string>(FILTER_ALL);
  const [patternFilter, setPatternFilter] = useState<string>(FILTER_ALL);
  const [query, setQuery] = useState("");

  const allActionable = useMemo(() => {
    return (data?.items ?? [])
      .filter((item) => actionsOf(item).length > 0)
      .filter((item) => matchesSegment(item, segmentParams));
  }, [data, segmentParams]);

  const patterns = useMemo(() => {
    return Array.from(new Set(allActionable.map((item) => item.pattern))).sort();
  }, [allActionable]);

  const actionable = useMemo(() => {
    const q = query.trim().toLowerCase();
    return allActionable
      .filter((item) => statusFilter === FILTER_ALL || (item.status ?? "todo") === statusFilter)
      .filter((item) => {
        const impact = item.evidence?.impact;
        return impactFilter === FILTER_ALL || impact === impactFilter;
      })
      .filter((item) => {
        const effort = item.evidence?.effort;
        return effortFilter === FILTER_ALL || effort === effortFilter;
      })
      .filter((item) => patternFilter === FILTER_ALL || item.pattern === patternFilter)
      .filter((item) => {
        if (!q) return true;
        return (
          item.title.toLowerCase().includes(q) ||
          item.summary.toLowerCase().includes(q) ||
          item.pattern.toLowerCase().includes(q) ||
          actionsOf(item).some((action) => action.toLowerCase().includes(q))
        );
      })
      .sort(
        (a, b) =>
          statusOrder(a.status) - statusOrder(b.status) ||
          priorityScore(b) - priorityScore(a),
      );
  }, [allActionable, effortFilter, impactFilter, patternFilter, query, statusFilter]);

  const counts = allActionable.reduce(
    (acc, item) => {
      acc[item.status ?? "todo"] += 1;
      return acc;
    },
    { todo: 0, ignored: 0, resolved: 0 } satisfies Record<InsightStatus, number>,
  );
  const filteredKeys = actionable.map((item) => item.insight_key);

  if (isLoading) {
    return <p className="text-[12px] italic text-text-3">Chargement...</p>;
  }
  if (!data || data.unavailable) {
    return (
      <div className="rounded-md border border-line bg-bg-2 p-4 text-[13px] text-text-3">
        Plan d'action indisponible pour cette session.
      </div>
    );
  }
  if (allActionable.length === 0) {
    return (
      <p className="text-[13px] text-text-3">
        Aucune action priorisee pour cette session.
      </p>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-3 gap-2">
        {(["todo", "resolved", "ignored"] as const).map((status) => (
          <div key={status} className="rounded-md border border-line bg-bg-2 p-3">
            <div className="font-mono text-[18px] font-bold text-text">
              {counts[status]}
            </div>
            <div className="mt-1 text-[11px] text-text-4">{STATUS_LABEL[status]}</div>
          </div>
        ))}
      </div>
      <div className="flex flex-wrap items-end gap-3 rounded-md border border-line bg-bg-2 p-3">
        <label className="flex flex-col gap-1 text-[11px] text-text-4">
          Recherche
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            className="w-48 rounded border border-line bg-bg px-2 py-1 text-[12px] text-text"
          />
        </label>
        <label className="flex flex-col gap-1 text-[11px] text-text-4">
          Statut
          <select
            value={statusFilter}
            onChange={(event) =>
              setStatusFilter(event.target.value as InsightStatus | typeof FILTER_ALL)
            }
            className="rounded border border-line bg-bg px-2 py-1 text-[12px] text-text"
          >
            <option value="all">Tous</option>
            <option value="todo">A faire</option>
            <option value="resolved">Resolu</option>
            <option value="ignored">Ignore</option>
          </select>
        </label>
        <label className="flex flex-col gap-1 text-[11px] text-text-4">
          Impact
          <select
            value={impactFilter}
            onChange={(event) => setImpactFilter(event.target.value)}
            className="rounded border border-line bg-bg px-2 py-1 text-[12px] text-text"
          >
            <option value="all">Tous</option>
            <option value="high">high</option>
            <option value="medium">medium</option>
            <option value="low">low</option>
          </select>
        </label>
        <label className="flex flex-col gap-1 text-[11px] text-text-4">
          Effort
          <select
            value={effortFilter}
            onChange={(event) => setEffortFilter(event.target.value)}
            className="rounded border border-line bg-bg px-2 py-1 text-[12px] text-text"
          >
            <option value="all">Tous</option>
            <option value="low">low</option>
            <option value="medium">medium</option>
            <option value="high">high</option>
          </select>
        </label>
        <label className="flex flex-col gap-1 text-[11px] text-text-4">
          Pattern
          <select
            value={patternFilter}
            onChange={(event) => setPatternFilter(event.target.value)}
            className="rounded border border-line bg-bg px-2 py-1 text-[12px] text-text"
          >
            <option value="all">Tous</option>
            {patterns.map((pattern) => (
              <option key={pattern} value={pattern}>
                {pattern}
              </option>
            ))}
          </select>
        </label>
        <div className="ml-auto flex gap-2">
          <a
            href={exportHref(sessionId, "csv", statusFilter, segmentParams)}
            className="rounded border border-line px-2 py-1 text-[11px] font-semibold text-text-2 hover:text-text"
          >
            CSV
          </a>
          <a
            href={exportHref(sessionId, "markdown", statusFilter, segmentParams)}
            className="rounded border border-line px-2 py-1 text-[11px] font-semibold text-text-2 hover:text-text"
          >
            Markdown
          </a>
        </div>
      </div>
      <div className="font-mono text-[11px] text-text-4">
        {actionable.length} / {allActionable.length} actions
      </div>
      <div className="flex flex-wrap items-center gap-2 rounded-md border border-line bg-bg-2 p-3">
        <span className="font-mono text-[11px] text-text-4">
          Selection: {filteredKeys.length}
        </span>
        {(["todo", "resolved", "ignored"] as const).map((status) => (
          <button
            key={status}
            type="button"
            disabled={filteredKeys.length === 0 || bulkUpdate.isPending}
            onClick={() =>
              bulkUpdate.mutate({
                insightKeys: filteredKeys,
                status,
                note: null,
              })
            }
            className={cn(
              "rounded border border-line px-2 py-1 text-[11px] font-semibold text-text-3 hover:text-text disabled:cursor-default disabled:opacity-50",
              STATUS_TONE[status],
            )}
          >
            Marquer {STATUS_LABEL[status]}
          </button>
        ))}
      </div>
      <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
        {actionable.map((insight) => (
          <ActionItem
            key={insight.insight_key}
            insight={insight}
            pending={update.isPending}
            onUpdate={(status, note) =>
              update.mutate({
                insightKey: insight.insight_key,
                status,
                note,
              })
            }
          />
        ))}
      </div>
    </div>
  );
}

"use client";

/**
 * T-F-49 — Hook comparaison 2 sessions / 2 périodes.
 *
 * Backend prévu (Phase 3 T-B-46 / Phase 2 T-B-30) :
 *   GET /api/v1/sessions/{a}/diff?compare_to={b}
 *     ou GET /api/v1/sessions/{id}/diff?period_a=...&period_b=...
 *   → ComparePayload :
 *     {
 *       a: { session_id, label, kpis: { hits, bots, ratio_search_ai, p95_ttfb, ... } },
 *       b: { session_id, label, kpis: {...} },
 *       deltas: { [metric]: { absolute, percent, direction: "up"|"down"|"flat" } },
 *       per_template?: PerTemplateRow[],   // template, hits_a, hits_b, delta_pct
 *       timeline_a?: { day, hits }[],
 *       timeline_b?: { day, hits }[],
 *       url_diff?: { won: string[], lost: string[] },
 *     }
 *
 * Si endpoint absent → unavailable (fallback friendly).
 */
import { useQuery } from "@tanstack/react-query";

export interface CompareSessionSide {
  session_id: string;
  label: string;
  kpis: Record<string, number>;
}

export interface DeltaValue {
  absolute: number;
  percent: number | null;
  direction: "up" | "down" | "flat";
}

export interface PerTemplateRow {
  template: string;
  hits_a: number;
  hits_b: number;
  delta_pct: number | null;
}

export interface TimelineDay {
  day: string;
  hits: number;
}

export interface ComparePayload {
  a: CompareSessionSide;
  b: CompareSessionSide;
  deltas: Record<string, DeltaValue>;
  per_template?: PerTemplateRow[];
  timeline_a?: TimelineDay[];
  timeline_b?: TimelineDay[];
  url_diff?: { won: string[]; lost: string[] };
}

interface Unavailable {
  unavailable: true;
}

interface SessionMeta {
  id: string;
  label: string;
  total_hits: number | null;
  googlebot_hits: number | null;
  ai_bot_hits: number | null;
  spoofed_hits: number | null;
}

interface StatsSummary {
  total_hits?: number;
  unique_urls?: number;
  unique_ips?: number;
  window_days?: number;
}

interface TemplateRow {
  template: string;
  hits: number;
  urls: number;
}

interface TopUrlPage {
  items: { url_path: string }[];
}

async function fetchJson<T>(
  url: string,
  signal?: AbortSignal,
): Promise<T> {
  const res = await fetch(url, { signal, cache: "no-store" });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return (await res.json()) as T;
}

async function fetchOptional<T>(
  url: string,
  signal?: AbortSignal,
): Promise<T | null> {
  try {
    return await fetchJson<T>(url, signal);
  } catch {
    return null;
  }
}

export interface UseCompareInput {
  sessionA: string;
  sessionB?: string;
  periodA?: string;
  periodB?: string;
}

function deltaValue(a: number, b: number): DeltaValue {
  const absolute = b - a;
  return {
    absolute,
    percent: a !== 0 ? (absolute / a) * 100 : null,
    direction: absolute > 0 ? "up" : absolute < 0 ? "down" : "flat",
  };
}

function deltasFor(a: Record<string, number>, b: Record<string, number>) {
  const keys = new Set([...Object.keys(a), ...Object.keys(b)]);
  return Object.fromEntries(
    Array.from(keys).map((key) => [key, deltaValue(a[key] ?? 0, b[key] ?? 0)]),
  );
}

function statusKpis(statuses: Record<string, number> | null): Record<string, number> {
  if (!statuses) return {};
  let four = 0;
  let five = 0;
  for (const [code, count] of Object.entries(statuses)) {
    const n = Number(code);
    if (n >= 400 && n < 500) four += count;
    if (n >= 500 && n < 600) five += count;
  }
  return { "4xx_count": four, "5xx_count": five };
}

function combineTemplates(a: TemplateRow[], b: TemplateRow[]): PerTemplateRow[] {
  const map = new Map<string, { a: number; b: number }>();
  for (const row of a) map.set(row.template, { a: row.hits, b: 0 });
  for (const row of b) {
    const current = map.get(row.template) ?? { a: 0, b: 0 };
    current.b = row.hits;
    map.set(row.template, current);
  }
  return Array.from(map.entries())
    .map(([template, values]) => ({
      template,
      hits_a: values.a,
      hits_b: values.b,
      delta_pct: values.a > 0 ? ((values.b - values.a) / values.a) * 100 : null,
    }))
    .sort((left, right) => Math.abs(right.hits_b - right.hits_a) - Math.abs(left.hits_b - left.hits_a))
    .slice(0, 100);
}

function splitPeriod(value?: string): { start: string; end: string } | null {
  if (!value) return null;
  const [start, end] = value.split("_");
  return start && end ? { start, end } : null;
}

async function compareSessions(
  sessionA: string,
  sessionB: string,
  signal?: AbortSignal,
): Promise<ComparePayload> {
  const [
    a,
    b,
    statusA,
    statusB,
    templatesA,
    templatesB,
    timelineA,
    timelineB,
    urlsA,
    urlsB,
  ] = await Promise.all([
    fetchJson<SessionMeta>(`/api/v1/sessions/${sessionA}`, signal),
    fetchJson<SessionMeta>(`/api/v1/sessions/${sessionB}`, signal),
    fetchOptional<Record<string, number>>(`/api/v1/sessions/${sessionA}/status-codes`, signal),
    fetchOptional<Record<string, number>>(`/api/v1/sessions/${sessionB}/status-codes`, signal),
    fetchOptional<TemplateRow[]>(`/api/v1/sessions/${sessionA}/by-template`, signal),
    fetchOptional<TemplateRow[]>(`/api/v1/sessions/${sessionB}/by-template`, signal),
    fetchOptional<TimelineDay[]>(`/api/v1/sessions/${sessionA}/timeline?bot_family=googlebot`, signal),
    fetchOptional<TimelineDay[]>(`/api/v1/sessions/${sessionB}/timeline?bot_family=googlebot`, signal),
    fetchOptional<TopUrlPage>(`/api/v1/sessions/${sessionA}/top-urls?per_page=100`, signal),
    fetchOptional<TopUrlPage>(`/api/v1/sessions/${sessionB}/top-urls?per_page=100`, signal),
  ]);
  const kpisA = {
    total_hits: a.total_hits ?? 0,
    googlebot_hits: a.googlebot_hits ?? 0,
    ai_bot_hits: a.ai_bot_hits ?? 0,
    spoofed_hits: a.spoofed_hits ?? 0,
    ...statusKpis(statusA),
  };
  const kpisB = {
    total_hits: b.total_hits ?? 0,
    googlebot_hits: b.googlebot_hits ?? 0,
    ai_bot_hits: b.ai_bot_hits ?? 0,
    spoofed_hits: b.spoofed_hits ?? 0,
    ...statusKpis(statusB),
  };
  const setA = new Set((urlsA?.items ?? []).map((row) => row.url_path));
  const setB = new Set((urlsB?.items ?? []).map((row) => row.url_path));
  return {
    a: { session_id: a.id, label: a.label, kpis: kpisA },
    b: { session_id: b.id, label: b.label, kpis: kpisB },
    deltas: deltasFor(kpisA, kpisB),
    per_template: combineTemplates(templatesA ?? [], templatesB ?? []),
    timeline_a: timelineA ?? [],
    timeline_b: timelineB ?? [],
    url_diff: {
      won: Array.from(setB).filter((url) => !setA.has(url)),
      lost: Array.from(setA).filter((url) => !setB.has(url)),
    },
  };
}

async function comparePeriods(
  sessionA: string,
  periodA: string,
  periodB: string,
  signal?: AbortSignal,
): Promise<ComparePayload> {
  const a = splitPeriod(periodA);
  const b = splitPeriod(periodB);
  if (!a || !b) throw new Error("invalid periods");
  const [session, statsA, statsB, diff] = await Promise.all([
    fetchJson<SessionMeta>(`/api/v1/sessions/${sessionA}`, signal),
    fetchJson<StatsSummary>(
      `/api/v1/sessions/${sessionA}/stats?from=${a.start}&to=${a.end}`,
      signal,
    ),
    fetchJson<StatsSummary>(
      `/api/v1/sessions/${sessionA}/stats?from=${b.start}&to=${b.end}`,
      signal,
    ),
    fetchOptional<{
      rows: { url_path: string; value_a: number; value_b: number; delta_pct: number | null }[];
    }>(
      `/api/v1/sessions/${sessionA}/diff?dimension=hits&from_a=${a.start}&to_a=${a.end}&from_b=${b.start}&to_b=${b.end}&limit=100`,
      signal,
    ),
  ]);
  const kpisA = {
    total_hits: statsA.total_hits ?? 0,
    unique_urls: statsA.unique_urls ?? 0,
    unique_ips: statsA.unique_ips ?? 0,
    window_days: statsA.window_days ?? 0,
  };
  const kpisB = {
    total_hits: statsB.total_hits ?? 0,
    unique_urls: statsB.unique_urls ?? 0,
    unique_ips: statsB.unique_ips ?? 0,
    window_days: statsB.window_days ?? 0,
  };
  return {
    a: { session_id: session.id, label: `${session.label} (${a.start} -> ${a.end})`, kpis: kpisA },
    b: { session_id: session.id, label: `${session.label} (${b.start} -> ${b.end})`, kpis: kpisB },
    deltas: deltasFor(kpisA, kpisB),
    per_template: (diff?.rows ?? []).map((row) => ({
      template: row.url_path,
      hits_a: row.value_a,
      hits_b: row.value_b,
      delta_pct: row.delta_pct,
    })),
  };
}

export function useCompare(input: UseCompareInput) {
  const { sessionA, sessionB, periodA, periodB } = input;
  const enabled = Boolean(sessionA) && (Boolean(sessionB) || Boolean(periodA && periodB));
  return useQuery<ComparePayload | Unavailable>({
    queryKey: ["compare", sessionA, sessionB ?? "", periodA ?? "", periodB ?? ""],
    queryFn: async ({ signal }) => {
      try {
        if (sessionB) return await compareSessions(sessionA, sessionB, signal);
        if (periodA && periodB) return await comparePeriods(sessionA, periodA, periodB, signal);
      } catch {
        return { unavailable: true };
      }
      return { unavailable: true };
    },
    enabled,
    staleTime: 60_000,
    retry: false,
  });
}

export function isCompareUnavailable<T>(
  d: T | Unavailable | undefined,
): d is Unavailable {
  return Boolean(d && typeof d === "object" && "unavailable" in d);
}

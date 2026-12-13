"use client";

/**
 * Phase B — Hooks pour les endpoints CrawlObserver.
 *
 * Endpoints backend : /api/v1/sessions/{id}/crawlobserver/*
 *
 * Tous les hooks renvoient une réponse "graceful" en cas d'erreur (404
 * si la session n'a pas encore de DuckDB, 500 si la migration 0006 n'a
 * pas tourne) plutot que de casser l'UI.
 */

import { useQuery, type UseQueryOptions } from "@tanstack/react-query";

import { queryKeys } from "@/lib/queryKeys";

// ---------------------------------------------------------------------------
// Types (alignés sur les schémas backend src/logs_analyzer/schemas/crawl.py)
// ---------------------------------------------------------------------------

export interface CrawlImportRow {
  id: string;
  external_source: string;
  external_session_id: string | null;
  label: string | null;
  imported_at: string;
  pages_count: number;
  links_count: number;
  robots_count: number;
  sitemaps_count: number;
  sitemap_urls_count: number;
  warnings_count: number;
  duration_ms: number | null;
}

export interface CrawlImportResponse {
  import_id: string;
  pages: number;
  links: number;
  robots: number;
  sitemaps: number;
  sitemap_urls: number;
  unknown_records: number;
  invalid_records: number;
  duration_ms: number;
  external_session_id: string | null;
  warnings: string[];
}

export interface CoverageResponse {
  in_logs_only: number;
  in_crawl_only: number;
  in_both: number;
  in_sitemap: number;
  in_sitemap_and_crawl: number;
  in_sitemap_and_logs: number;
  in_all_three: number;
  total_distinct_urls: number;
}

export interface DepthBucket {
  depth: number | null;
  urls: number;
  hits: number;
  avg_hits_per_url: number | null;
}

export interface PagerankBucket {
  bucket: number;
  pagerank_min: number | null;
  pagerank_max: number | null;
  urls: number;
  hits: number;
  avg_hits_per_url: number | null;
}

export interface IndexabilityWasteRow {
  url: string;
  crawl_status: number | null;
  index_reason: string | null;
  canonical_is_self: boolean | null;
  hits: number;
}

export interface CanonicalWasteRow {
  url: string;
  canonical: string | null;
  hits: number;
}

export interface StatusWasteRow {
  crawl_status: number | null;
  urls: number;
  hits: number;
}

export interface CrawlOrphanRow {
  url: string;
  depth: number | null;
  pagerank: number | null;
  is_indexable: boolean | null;
}

export interface LogOrphanRow {
  url_path: string | null;
  url_query: string | null;
  hits: number;
  last_hit: string | null;
}

export interface TemplateRatioRow {
  template: string | null;
  crawl_urls: number;
  hits: number;
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function path(sessionId: string, suffix: string): string {
  return `/api/v1/sessions/${encodeURIComponent(sessionId)}/crawlobserver${suffix}`;
}

async function fetchJson<T>(
  url: string,
  signal?: AbortSignal,
  fallback?: T,
): Promise<T> {
  try {
    const res = await fetch(url, { signal, cache: "no-store" });
    if (!res.ok) {
      if (fallback !== undefined) return fallback;
      throw new Error(`${res.status} ${url}`);
    }
    return (await res.json()) as T;
  } catch (e) {
    if (fallback !== undefined) return fallback;
    throw e;
  }
}

const KEY = "crawlobserver" as const;

function key(sessionId: string, ...rest: string[]) {
  return [...queryKeys.sessions.detail(sessionId), KEY, ...rest] as const;
}

// ---------------------------------------------------------------------------
// Imports listing
// ---------------------------------------------------------------------------

export function useCrawlImports(
  sessionId: string,
  opts: { enabled?: boolean } = {},
) {
  return useQuery<CrawlImportRow[]>({
    queryKey: key(sessionId, "imports"),
    queryFn: ({ signal }) =>
      fetchJson(path(sessionId, "/imports"), signal, []),
    enabled: opts.enabled ?? Boolean(sessionId),
    staleTime: 30_000,
  });
}

// ---------------------------------------------------------------------------
// Coverage / charts / waste / orphans
// ---------------------------------------------------------------------------

const ZERO_COVERAGE: CoverageResponse = {
  in_logs_only: 0,
  in_crawl_only: 0,
  in_both: 0,
  in_sitemap: 0,
  in_sitemap_and_crawl: 0,
  in_sitemap_and_logs: 0,
  in_all_three: 0,
  total_distinct_urls: 0,
};

export function useCrawlCoverage(
  sessionId: string,
  opts: { bot?: string; enabled?: boolean } = {},
) {
  const bot = opts.bot ?? "googlebot";
  return useQuery<CoverageResponse>({
    queryKey: key(sessionId, "coverage", bot),
    queryFn: ({ signal }) =>
      fetchJson(
        path(sessionId, `/coverage?bot_family=${encodeURIComponent(bot)}`),
        signal,
        ZERO_COVERAGE,
      ),
    enabled: opts.enabled ?? Boolean(sessionId),
    staleTime: 30_000,
  });
}

export function useDepthVsBot(
  sessionId: string,
  opts: { bot?: string; enabled?: boolean } = {},
) {
  const bot = opts.bot ?? "googlebot";
  return useQuery<DepthBucket[]>({
    queryKey: key(sessionId, "depth-vs-bot", bot),
    queryFn: ({ signal }) =>
      fetchJson(
        path(sessionId, `/depth-vs-bot?bot_family=${encodeURIComponent(bot)}`),
        signal,
        [],
      ),
    enabled: opts.enabled ?? Boolean(sessionId),
    staleTime: 30_000,
  });
}

export function usePagerankVsBot(
  sessionId: string,
  opts: { bot?: string; buckets?: number; enabled?: boolean } = {},
) {
  const bot = opts.bot ?? "googlebot";
  const buckets = opts.buckets ?? 10;
  return useQuery<PagerankBucket[]>({
    queryKey: key(sessionId, "pagerank-vs-bot", bot, String(buckets)),
    queryFn: ({ signal }) =>
      fetchJson(
        path(
          sessionId,
          `/pagerank-vs-bot?bot_family=${encodeURIComponent(bot)}&buckets=${buckets}`,
        ),
        signal,
        [],
      ),
    enabled: opts.enabled ?? Boolean(sessionId),
    staleTime: 30_000,
  });
}

export function useIndexabilityWaste(
  sessionId: string,
  opts: { bot?: string; limit?: number; enabled?: boolean } = {},
) {
  const bot = opts.bot ?? "googlebot";
  const limit = opts.limit ?? 200;
  return useQuery<IndexabilityWasteRow[]>({
    queryKey: key(sessionId, "indexability-waste", bot, String(limit)),
    queryFn: ({ signal }) =>
      fetchJson(
        path(
          sessionId,
          `/indexability-waste?bot_family=${encodeURIComponent(bot)}&limit=${limit}`,
        ),
        signal,
        [],
      ),
    enabled: opts.enabled ?? Boolean(sessionId),
    staleTime: 30_000,
  });
}

export function useCanonicalWaste(
  sessionId: string,
  opts: { bot?: string; limit?: number; enabled?: boolean } = {},
) {
  const bot = opts.bot ?? "googlebot";
  const limit = opts.limit ?? 200;
  return useQuery<CanonicalWasteRow[]>({
    queryKey: key(sessionId, "canonical-waste", bot, String(limit)),
    queryFn: ({ signal }) =>
      fetchJson(
        path(
          sessionId,
          `/canonical-waste?bot_family=${encodeURIComponent(bot)}&limit=${limit}`,
        ),
        signal,
        [],
      ),
    enabled: opts.enabled ?? Boolean(sessionId),
    staleTime: 30_000,
  });
}

export function useCrawlOrphans(
  sessionId: string,
  opts: { bot?: string; limit?: number; enabled?: boolean } = {},
) {
  const bot = opts.bot ?? "googlebot";
  const limit = opts.limit ?? 200;
  return useQuery<CrawlOrphanRow[]>({
    queryKey: key(sessionId, "orphans-crawl", bot, String(limit)),
    queryFn: ({ signal }) =>
      fetchJson(
        path(
          sessionId,
          `/orphans/crawl?bot_family=${encodeURIComponent(bot)}&limit=${limit}`,
        ),
        signal,
        [],
      ),
    enabled: opts.enabled ?? Boolean(sessionId),
    staleTime: 30_000,
  });
}

export function useLogOrphans(
  sessionId: string,
  opts: { bot?: string; limit?: number; enabled?: boolean } = {},
) {
  const bot = opts.bot ?? "googlebot";
  const limit = opts.limit ?? 200;
  return useQuery<LogOrphanRow[]>({
    queryKey: key(sessionId, "orphans-logs", bot, String(limit)),
    queryFn: ({ signal }) =>
      fetchJson(
        path(
          sessionId,
          `/orphans/logs?bot_family=${encodeURIComponent(bot)}&limit=${limit}`,
        ),
        signal,
        [],
      ),
    enabled: opts.enabled ?? Boolean(sessionId),
    staleTime: 30_000,
  });
}

// ---------------------------------------------------------------------------
// Mutation : import (multipart upload)
// ---------------------------------------------------------------------------

export interface CrawlImportArgs {
  sessionId: string;
  file: File;
  label?: string;
  externalSessionId?: string;
  replaceExisting?: boolean;
  enrichLogs?: boolean;
}

export async function uploadCrawlObserverExport(
  args: CrawlImportArgs,
  signal?: AbortSignal,
): Promise<CrawlImportResponse> {
  const params = new URLSearchParams();
  if (args.label) params.set("label", args.label);
  if (args.externalSessionId)
    params.set("external_session_id", args.externalSessionId);
  if (args.replaceExisting !== undefined)
    params.set("replace_existing", String(args.replaceExisting));
  if (args.enrichLogs !== undefined)
    params.set("enrich_logs", String(args.enrichLogs));
  const qs = params.toString();
  const url = path(args.sessionId, `/import${qs ? `?${qs}` : ""}`);

  const form = new FormData();
  form.append("file", args.file);

  const res = await fetch(url, {
    method: "POST",
    body: form,
    signal,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`${res.status} ${url}: ${text}`);
  }
  return (await res.json()) as CrawlImportResponse;
}

// ---------------------------------------------------------------------------
// Phase C — endpoints distants (CrawlObserver API)
// ---------------------------------------------------------------------------

export interface RemoteHealth {
  base_url: string;
  reachable: boolean;
  detail: string | null;
}

export interface RemoteSessionRow {
  id: string;
  status: string;
  started_at: string | null;
  finished_at: string | null;
  pages_crawled: number;
  seed_urls: string[];
  user_agent: string | null;
  project_id: string | null;
  label: string | null;
  is_running: boolean;
  is_queued: boolean;
}

export interface RemoteSessionsResponse {
  items: RemoteSessionRow[];
  total: number;
}

const REMOTE_KEY = ["crawlobserver", "remote"] as const;

export function useRemoteHealth(opts: { enabled?: boolean } = {}) {
  return useQuery<RemoteHealth>({
    queryKey: [...REMOTE_KEY, "health"],
    queryFn: ({ signal }) =>
      fetchJson(`/api/v1/crawlobserver/remote/health`, signal, {
        base_url: "",
        reachable: false,
        detail: "fetch failed",
      } satisfies RemoteHealth),
    enabled: opts.enabled ?? true,
    staleTime: 30_000,
    retry: false,
  });
}

export function useRemoteSessions(
  opts: {
    limit?: number;
    offset?: number;
    search?: string;
    enabled?: boolean;
  } = {},
) {
  const limit = opts.limit ?? 50;
  const offset = opts.offset ?? 0;
  const search = opts.search ?? "";
  return useQuery<RemoteSessionsResponse>({
    queryKey: [...REMOTE_KEY, "sessions", limit, offset, search],
    queryFn: ({ signal }) => {
      const params = new URLSearchParams({
        limit: String(limit),
        offset: String(offset),
      });
      if (search) params.set("search", search);
      return fetchJson(
        `/api/v1/crawlobserver/remote/sessions?${params.toString()}`,
        signal,
      );
    },
    enabled: opts.enabled ?? true,
    staleTime: 15_000,
    retry: false,
  });
}

export interface RemoteImportArgs {
  sessionId: string;
  remoteSessionId: string;
  label?: string;
  includeHtml?: boolean;
  replaceExisting?: boolean;
  enrichLogs?: boolean;
}

export async function importFromRemote(
  args: RemoteImportArgs,
  signal?: AbortSignal,
): Promise<CrawlImportResponse> {
  const url = `/api/v1/sessions/${encodeURIComponent(args.sessionId)}/crawlobserver/import-from-remote`;
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      remote_session_id: args.remoteSessionId,
      label: args.label,
      include_html: args.includeHtml ?? false,
      replace_existing: args.replaceExisting ?? true,
      enrich_logs: args.enrichLogs ?? true,
    }),
    signal,
  });
  if (!res.ok) {
    throw new Error(`${res.status} ${url}: ${await res.text()}`);
  }
  return (await res.json()) as CrawlImportResponse;
}

// re-export pour autocomplétion via _options
export type { UseQueryOptions };

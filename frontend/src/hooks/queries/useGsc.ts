"use client";

/**
 * Phase E — Hooks pour les endpoints GSC.
 *
 * Endpoints backend : /api/v1/sessions/{id}/gsc/*
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { queryKeys } from "@/lib/queryKeys";

// ---------------------------------------------------------------------------
// Types alignés avec backend src/logs_analyzer/schemas/gsc.py
// ---------------------------------------------------------------------------

export interface GscImportResponse {
  import_id: string;
  kind: string;
  rows: number;
  duration_ms: number;
  invalid_rows: number;
  file_name: string | null;
  warnings: string[];
}

export interface GscImportRow {
  id: string;
  source: string;
  kind: string;
  label: string | null;
  file_name: string | null;
  imported_at: string;
  row_count: number;
  duration_ms: number | null;
}

export interface GscOverlap {
  gsc_total: number;
  logs_total: number;
  crawl_total: number;
  gsc_only: number;
  gsc_and_logs: number;
  gsc_and_crawl: number;
  gsc_in_all: number;
}

export interface GscNoCrawlRow {
  page_url: string;
  clicks: number;
  impressions: number;
  position: number | null;
}

export interface GscNoClicksRow {
  url: string;
  hits: number;
  clicks: number;
  impressions: number;
}

export interface GscHighPrLowImpressionsRow {
  url: string;
  pagerank: number | null;
  impressions: number;
  clicks: number;
}

export interface GscQueryRow {
  query: string;
  clicks: number;
  impressions: number;
  position: number | null;
  ctr: number | null;
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function path(sessionId: string, suffix: string): string {
  return `/api/v1/sessions/${encodeURIComponent(sessionId)}/gsc${suffix}`;
}

async function fetchJson<T>(
  url: string,
  signal: AbortSignal | undefined,
  fallback: T,
): Promise<T> {
  try {
    const res = await fetch(url, { signal, cache: "no-store" });
    if (!res.ok) return fallback;
    return (await res.json()) as T;
  } catch {
    return fallback;
  }
}

const KEY = "gsc" as const;

function key(sessionId: string, ...rest: string[]) {
  return [...queryKeys.sessions.detail(sessionId), KEY, ...rest] as const;
}

// ---------------------------------------------------------------------------
// Imports
// ---------------------------------------------------------------------------

export function useGscImports(
  sessionId: string,
  opts: { enabled?: boolean } = {},
) {
  return useQuery<GscImportRow[]>({
    queryKey: key(sessionId, "imports"),
    queryFn: ({ signal }) =>
      fetchJson(path(sessionId, "/imports"), signal, []),
    enabled: opts.enabled ?? Boolean(sessionId),
    staleTime: 30_000,
  });
}

export interface GscUploadArgs {
  sessionId: string;
  file: File;
  label?: string;
}

// ---------------------------------------------------------------------------
// Service Account — property picker + sync
// ---------------------------------------------------------------------------

export interface GscPropertyRow {
  siteUrl: string;
  permissionLevel: string;
}

export interface GscPropertiesResponse {
  items: GscPropertyRow[];
  selected: string | null;
}

export function useGscProperties(sessionId: string) {
  return useQuery<GscPropertiesResponse>({
    queryKey: key(sessionId, "properties"),
    queryFn: async ({ signal }) => {
      const res = await fetch(path(sessionId, "/properties"), {
        signal,
        cache: "no-store",
      });
      if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
      return (await res.json()) as GscPropertiesResponse;
    },
    enabled: Boolean(sessionId),
    staleTime: 60_000,
    retry: false,
  });
}

export function useGscConnect() {
  const qc = useQueryClient();
  return useMutation<
    { property: string; session_id: string },
    Error,
    { sessionId: string; property: string }
  >({
    mutationFn: async ({ sessionId, property }) => {
      const res = await fetch(path(sessionId, "/connect"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ property }),
      });
      if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
      return await res.json();
    },
    onSuccess: (_, vars) => {
      qc.invalidateQueries({ queryKey: key(vars.sessionId, "properties") });
      qc.invalidateQueries({ queryKey: queryKeys.sessions.detail(vars.sessionId) });
    },
  });
}

export interface GscSyncArgs {
  sessionId: string;
  from?: string; // YYYY-MM-DD
  to?: string;
}

export function useGscSync() {
  const qc = useQueryClient();
  return useMutation<GscImportResponse, Error, GscSyncArgs>({
    mutationFn: async ({ sessionId, from, to }) => {
      const params = new URLSearchParams();
      if (from) params.set("from", from);
      if (to) params.set("to", to);
      const url = path(
        sessionId,
        `/sync${params.toString() ? `?${params.toString()}` : ""}`,
      );
      const res = await fetch(url, { method: "POST" });
      if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
      return (await res.json()) as GscImportResponse;
    },
    onSuccess: (_, vars) => {
      qc.invalidateQueries({ queryKey: queryKeys.sessions.detail(vars.sessionId) });
    },
  });
}

export function useGscUpload() {
  const qc = useQueryClient();
  return useMutation<GscImportResponse, Error, GscUploadArgs>({
    mutationFn: async ({ sessionId, file, label }) => {
      const params = new URLSearchParams();
      if (label) params.set("label", label);
      const url = path(sessionId, `/import${params.toString() ? `?${params.toString()}` : ""}`);
      const form = new FormData();
      form.append("file", file);
      const res = await fetch(url, { method: "POST", body: form });
      if (!res.ok) {
        throw new Error(`${res.status} ${await res.text()}`);
      }
      return (await res.json()) as GscImportResponse;
    },
    onSuccess: (_, vars) => {
      qc.invalidateQueries({ queryKey: queryKeys.sessions.detail(vars.sessionId) });
    },
  });
}

// ---------------------------------------------------------------------------
// Analytics
// ---------------------------------------------------------------------------

const ZERO_OVERLAP: GscOverlap = {
  gsc_total: 0,
  logs_total: 0,
  crawl_total: 0,
  gsc_only: 0,
  gsc_and_logs: 0,
  gsc_and_crawl: 0,
  gsc_in_all: 0,
};

export function useGscOverlap(
  sessionId: string,
  opts: { bot?: string; enabled?: boolean } = {},
) {
  const bot = opts.bot ?? "googlebot";
  return useQuery<GscOverlap>({
    queryKey: key(sessionId, "overlap", bot),
    queryFn: ({ signal }) =>
      fetchJson(
        path(sessionId, `/overlap?bot_family=${encodeURIComponent(bot)}`),
        signal,
        ZERO_OVERLAP,
      ),
    enabled: opts.enabled ?? Boolean(sessionId),
    staleTime: 30_000,
  });
}

export function useGscPagesNoCrawl(
  sessionId: string,
  opts: { bot?: string; minImpressions?: number; limit?: number; enabled?: boolean } = {},
) {
  const bot = opts.bot ?? "googlebot";
  const minImpressions = opts.minImpressions ?? 10;
  const limit = opts.limit ?? 100;
  return useQuery<GscNoCrawlRow[]>({
    queryKey: key(sessionId, "pages-no-crawl", bot, String(minImpressions), String(limit)),
    queryFn: ({ signal }) =>
      fetchJson(
        path(
          sessionId,
          `/pages-no-crawl?bot_family=${encodeURIComponent(bot)}` +
            `&min_impressions=${minImpressions}&limit=${limit}`,
        ),
        signal,
        [],
      ),
    enabled: opts.enabled ?? Boolean(sessionId),
    staleTime: 30_000,
  });
}

export function useGscPagesNoClicks(
  sessionId: string,
  opts: { bot?: string; minBotHits?: number; limit?: number; enabled?: boolean } = {},
) {
  const bot = opts.bot ?? "googlebot";
  const minBotHits = opts.minBotHits ?? 1;
  const limit = opts.limit ?? 100;
  return useQuery<GscNoClicksRow[]>({
    queryKey: key(sessionId, "pages-no-clicks", bot, String(minBotHits), String(limit)),
    queryFn: ({ signal }) =>
      fetchJson(
        path(
          sessionId,
          `/pages-no-clicks?bot_family=${encodeURIComponent(bot)}` +
            `&min_bot_hits=${minBotHits}&limit=${limit}`,
        ),
        signal,
        [],
      ),
    enabled: opts.enabled ?? Boolean(sessionId),
    staleTime: 30_000,
  });
}

export function useGscHighPrLowImpressions(
  sessionId: string,
  opts: { quantile?: number; maxImpressions?: number; limit?: number; enabled?: boolean } = {},
) {
  const quantile = opts.quantile ?? 0.7;
  const maxImpressions = opts.maxImpressions ?? 10;
  const limit = opts.limit ?? 100;
  return useQuery<GscHighPrLowImpressionsRow[]>({
    queryKey: key(
      sessionId,
      "high-pr-low-imp",
      String(quantile),
      String(maxImpressions),
      String(limit),
    ),
    queryFn: ({ signal }) =>
      fetchJson(
        path(
          sessionId,
          `/high-pr-low-impressions?pagerank_quantile=${quantile}` +
            `&max_impressions=${maxImpressions}&limit=${limit}`,
        ),
        signal,
        [],
      ),
    enabled: opts.enabled ?? Boolean(sessionId),
    staleTime: 30_000,
  });
}

export function useGscTopQueries(
  sessionId: string,
  opts: { sort?: "clicks" | "impressions"; limit?: number; enabled?: boolean } = {},
) {
  const sort = opts.sort ?? "clicks";
  const limit = opts.limit ?? 100;
  return useQuery<GscQueryRow[]>({
    queryKey: key(sessionId, "top-queries", sort, String(limit)),
    queryFn: ({ signal }) =>
      fetchJson(
        path(sessionId, `/top-queries?sort=${sort}&limit=${limit}`),
        signal,
        [],
      ),
    enabled: opts.enabled ?? Boolean(sessionId),
    staleTime: 30_000,
  });
}

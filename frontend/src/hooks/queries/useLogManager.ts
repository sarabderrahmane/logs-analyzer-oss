"use client";

/**
 * Phase D — Hooks pour le Log Manager.
 *
 * Endpoints backend : /api/v1/sessions/{id}/log-manager/*
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { queryKeys } from "@/lib/queryKeys";

export interface IngestFileRow {
  id: string;
  job_id: string | null;
  file_name: string;
  file_path: string | null;
  size_bytes: number | null;
  ingested_at: string;
  duration_ms: number | null;
  status: string;
  error: string | null;
  detected_format: string | null;
  timezone_assumed: string | null;
  total_lines: number;
  parsed_hits: number;
  rejected_lines: number;
  error_rate: number;
  window_start: string | null;
  window_end: string | null;
  bot_hits: number;
  seo_visit_hits: number;
  mode: string | null;
}

export interface IngestFilesResponse {
  items: IngestFileRow[];
  total: number;
  aggregate_total_lines: number;
  aggregate_parsed_hits: number;
  aggregate_rejected_lines: number;
  aggregate_error_rate: number;
}

export interface ParseErrorRow {
  ingest_file_id: string;
  line_number: number;
  raw_line: string | null;
  reason: string | null;
  recorded_at: string | null;
}

const EMPTY: IngestFilesResponse = {
  items: [],
  total: 0,
  aggregate_total_lines: 0,
  aggregate_parsed_hits: 0,
  aggregate_rejected_lines: 0,
  aggregate_error_rate: 0,
};

function key(sessionId: string, ...rest: string[]) {
  return [...queryKeys.sessions.detail(sessionId), "log-manager", ...rest] as const;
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

export function useLogManager(
  sessionId: string,
  opts: { enabled?: boolean } = {},
) {
  return useQuery<IngestFilesResponse>({
    queryKey: key(sessionId, "files"),
    queryFn: ({ signal }) =>
      fetchJson(
        `/api/v1/sessions/${encodeURIComponent(sessionId)}/log-manager`,
        signal,
        EMPTY,
      ),
    enabled: opts.enabled ?? Boolean(sessionId),
    staleTime: 15_000,
  });
}

export function useParseErrors(
  sessionId: string,
  ingestFileId: string | null,
  opts: { limit?: number; enabled?: boolean } = {},
) {
  const limit = opts.limit ?? 100;
  return useQuery<ParseErrorRow[]>({
    queryKey: key(sessionId, "errors", ingestFileId ?? "all", String(limit)),
    queryFn: ({ signal }) => {
      const params = new URLSearchParams({ limit: String(limit) });
      if (ingestFileId) params.set("ingest_file_id", ingestFileId);
      return fetchJson(
        `/api/v1/sessions/${encodeURIComponent(sessionId)}/log-manager/errors?${params.toString()}`,
        signal,
        [] as ParseErrorRow[],
      );
    },
    enabled: opts.enabled ?? Boolean(sessionId),
    staleTime: 15_000,
  });
}

export interface ReprocessResult {
  job_id: string;
  status: string;
  file_name: string;
}

export function useReprocess(sessionId: string) {
  const qc = useQueryClient();
  return useMutation<
    ReprocessResult,
    Error,
    { ingestFileId: string; mode?: string }
  >({
    mutationFn: async ({ ingestFileId, mode = "replace" }) => {
      const url =
        `/api/v1/sessions/${encodeURIComponent(sessionId)}/log-manager/reprocess` +
        `?ingest_file_id=${encodeURIComponent(ingestFileId)}` +
        `&mode=${encodeURIComponent(mode)}`;
      const res = await fetch(url, { method: "POST" });
      if (!res.ok) {
        throw new Error(`${res.status} ${await res.text()}`);
      }
      return (await res.json()) as ReprocessResult;
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.sessions.detail(sessionId) });
    },
  });
}

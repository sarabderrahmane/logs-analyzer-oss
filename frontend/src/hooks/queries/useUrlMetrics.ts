"use client";

/**
 * Phase 6.2 — Métriques externes par URL (marge, position, conversions…).
 *
 * Catalogue + import CSV + suppression. Types locaux (endpoints pas
 * encore dans api-types.ts).
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

export interface UrlMetricDef {
  metric: string;
  kind: "number" | "text";
  urls: number;
  min_value: number | null;
  max_value: number | null;
  imported_at: string | null;
  source_file: string | null;
}

export interface UrlMetricsImportResult {
  metrics: UrlMetricDef[];
  rows_imported: number;
  rows_skipped: number;
}

const metricsKey = (sessionId: string) =>
  ["sessions", "detail", sessionId, "url-metrics"] as const;

export function useUrlMetrics(
  sessionId: string,
  opts: { enabled?: boolean } = {},
) {
  return useQuery<UrlMetricDef[]>({
    queryKey: metricsKey(sessionId),
    queryFn: async ({ signal }) => {
      const res = await fetch(
        `/api/v1/sessions/${encodeURIComponent(sessionId)}/metrics`,
        { signal, cache: "no-store" },
      );
      if (!res.ok) throw new Error(`metrics ${res.status}`);
      return (await res.json()) as UrlMetricDef[];
    },
    enabled: opts.enabled ?? Boolean(sessionId),
    staleTime: 30_000,
  });
}

export function useImportUrlMetrics(sessionId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (file: File): Promise<UrlMetricsImportResult> => {
      const fd = new FormData();
      fd.append("file", file);
      const res = await fetch(
        `/api/v1/sessions/${encodeURIComponent(sessionId)}/metrics/import`,
        { method: "POST", body: fd },
      );
      if (!res.ok) {
        let detail = `import ${res.status}`;
        try {
          const body = (await res.json()) as {
            error?: { message?: string };
            detail?: string;
          };
          detail = body.error?.message ?? body.detail ?? detail;
        } catch {
          // corps non JSON — on garde le statut.
        }
        throw new Error(detail);
      }
      return (await res.json()) as UrlMetricsImportResult;
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: metricsKey(sessionId) });
    },
  });
}

export function useGa4Metrics() {
  return useQuery<Record<string, string>>({
    queryKey: ["ga4", "metrics"],
    queryFn: async ({ signal }) => {
      const res = await fetch("/api/v1/sessions/metrics/ga4/metrics", {
        signal,
        cache: "no-store",
      });
      if (!res.ok) throw new Error(`ga4 metrics ${res.status}`);
      return (await res.json()) as Record<string, string>;
    },
    staleTime: 5 * 60_000,
  });
}

export function useGa4Sync(sessionId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (input: {
      property_id: string;
      metric: string;
      days: number;
    }): Promise<UrlMetricsImportResult> => {
      const res = await fetch(
        `/api/v1/sessions/${encodeURIComponent(sessionId)}/metrics/ga4-sync`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(input),
        },
      );
      if (!res.ok) {
        let detail = `ga4 sync ${res.status}`;
        try {
          const body = (await res.json()) as {
            error?: { message?: string };
            detail?: string;
          };
          detail = body.error?.message ?? body.detail ?? detail;
        } catch {
          // corps non JSON.
        }
        throw new Error(detail);
      }
      return (await res.json()) as UrlMetricsImportResult;
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: metricsKey(sessionId) });
    },
  });
}

export function useMatomoMetrics() {
  return useQuery<Record<string, string>>({
    queryKey: ["matomo", "metrics"],
    queryFn: async ({ signal }) => {
      const res = await fetch("/api/v1/sessions/metrics/matomo/metrics", {
        signal,
        cache: "no-store",
      });
      if (!res.ok) throw new Error(`matomo metrics ${res.status}`);
      return (await res.json()) as Record<string, string>;
    },
    staleTime: 5 * 60_000,
  });
}

export function useMatomoSync(sessionId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (input: {
      base_url: string;
      token_auth: string;
      site_id: string;
      metric: string;
      days: number;
    }): Promise<UrlMetricsImportResult> => {
      const res = await fetch(
        `/api/v1/sessions/${encodeURIComponent(sessionId)}/metrics/matomo-sync`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(input),
        },
      );
      if (!res.ok) {
        let detail = `matomo sync ${res.status}`;
        try {
          const body = (await res.json()) as {
            error?: { message?: string };
            detail?: string;
          };
          detail = body.error?.message ?? body.detail ?? detail;
        } catch {
          // corps non JSON.
        }
        throw new Error(detail);
      }
      return (await res.json()) as UrlMetricsImportResult;
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: metricsKey(sessionId) });
    },
  });
}

export function useSplunkSync(sessionId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (input: {
      base_url: string;
      token: string;
      search: string;
      url_field: string;
      value_field: string;
      metric_name: string;
      days: number;
    }): Promise<UrlMetricsImportResult> => {
      const res = await fetch(
        `/api/v1/sessions/${encodeURIComponent(sessionId)}/metrics/splunk-sync`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(input),
        },
      );
      if (!res.ok) {
        let detail = `splunk sync ${res.status}`;
        try {
          const body = (await res.json()) as {
            error?: { message?: string };
            detail?: string;
          };
          detail = body.error?.message ?? body.detail ?? detail;
        } catch {
          // corps non JSON.
        }
        throw new Error(detail);
      }
      return (await res.json()) as UrlMetricsImportResult;
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: metricsKey(sessionId) });
    },
  });
}

export function useBigQuerySync(sessionId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (input: {
      project_id: string;
      query: string;
      url_column: string;
      value_column: string;
      metric_name: string;
    }): Promise<UrlMetricsImportResult> => {
      const res = await fetch(
        `/api/v1/sessions/${encodeURIComponent(sessionId)}/metrics/bigquery-sync`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(input),
        },
      );
      if (!res.ok) {
        let detail = `bigquery sync ${res.status}`;
        try {
          const body = (await res.json()) as {
            error?: { message?: string };
            detail?: string;
          };
          detail = body.error?.message ?? body.detail ?? detail;
        } catch {
          // corps non JSON.
        }
        throw new Error(detail);
      }
      return (await res.json()) as UrlMetricsImportResult;
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: metricsKey(sessionId) });
    },
  });
}

export function useDeleteUrlMetric(sessionId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (metric: string): Promise<void> => {
      const res = await fetch(
        `/api/v1/sessions/${encodeURIComponent(sessionId)}/metrics/${encodeURIComponent(metric)}`,
        { method: "DELETE" },
      );
      if (!res.ok && res.status !== 404) {
        throw new Error(`delete metric ${res.status}`);
      }
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: metricsKey(sessionId) });
    },
  });
}

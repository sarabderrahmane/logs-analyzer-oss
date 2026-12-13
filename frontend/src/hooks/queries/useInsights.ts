"use client";

/**
 * T-F-44 — Hook insights backend Phase 3.
 *
 * Backend endpoint /insights → liste d'anomalies avec severity, pattern,
 * evidence, and drill action. Si absent → unavailable fallback.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { queryKeys } from "@/lib/queryKeys";

export type InsightSeverity = "critical" | "major" | "minor" | "info";
export type InsightStatus = "todo" | "ignored" | "resolved";

export interface Insight {
  id: string;
  insight_key: string;
  session_id?: string;
  severity: InsightSeverity;
  pattern: string;
  title: string;
  summary: string;
  evidence?: Record<string, unknown>;
  score?: number;
  drill?: { type: string; payload: Record<string, unknown> };
  created_at?: string;
  detected_at?: string;
  status?: InsightStatus;
  status_note?: string | null;
  status_updated_at?: string | null;
}

export interface InsightsResponse {
  total: number;
  items: Insight[];
  unavailable?: true;
}

const KEY = "insights" as const;

async function fetchInsights(
  sessionId: string,
  signal?: AbortSignal,
): Promise<InsightsResponse> {
  try {
    const res = await fetch(
      `/api/v1/sessions/${encodeURIComponent(sessionId)}/insights`,
      { signal, cache: "no-store" },
    );
    if (!res.ok) return { total: 0, items: [], unavailable: true };
    return (await res.json()) as InsightsResponse;
  } catch {
    return { total: 0, items: [], unavailable: true };
  }
}

export function useInsights(sessionId: string) {
  return useQuery<InsightsResponse>({
    queryKey: [...queryKeys.sessions.detail(sessionId), KEY],
    queryFn: ({ signal }) => fetchInsights(sessionId, signal),
    enabled: Boolean(sessionId),
    staleTime: 60_000,
    retry: false,
  });
}

export function useUpdateInsightStatus(sessionId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({
      insightKey,
      status,
      note,
    }: {
      insightKey: string;
      status: InsightStatus;
      note?: string | null;
    }) => {
      const res = await fetch(
        `/api/v1/sessions/${encodeURIComponent(sessionId)}/insights/${encodeURIComponent(insightKey)}/status`,
        {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ status, note: note ?? null }),
        },
      );
      if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
      return (await res.json()) as {
        insight_key: string;
        status: InsightStatus;
        note?: string | null;
      };
    },
    onSuccess: () => {
      void qc.invalidateQueries({
        queryKey: [...queryKeys.sessions.detail(sessionId), KEY],
      });
    },
  });
}

export function useBulkUpdateInsightStatus(sessionId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({
      insightKeys,
      status,
      note,
    }: {
      insightKeys: string[];
      status: InsightStatus;
      note?: string | null;
    }) => {
      const res = await fetch(
        `/api/v1/sessions/${encodeURIComponent(sessionId)}/insights/statuses`,
        {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            insight_keys: insightKeys,
            status,
            note: note ?? null,
          }),
        },
      );
      if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
      return (await res.json()) as { updated: number };
    },
    onSuccess: () => {
      void qc.invalidateQueries({
        queryKey: [...queryKeys.sessions.detail(sessionId), KEY],
      });
    },
  });
}

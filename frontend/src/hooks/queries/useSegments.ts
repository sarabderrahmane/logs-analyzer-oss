"use client";

/**
 * Phase 6.1 — Segments nommés centralisés.
 *
 * `GET /sessions/{id}/segments` renvoie les segments applicables à la
 * session (portée session ∪ projet ∪ globale, du plus spécifique au
 * plus large). Création/suppression via mutations avec invalidation du
 * cache. Types locaux (endpoints pas encore dans api-types.ts).
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { SegmentBackendParams } from "@/lib/segments";

export type SegmentScope = "session" | "project" | "global";

export interface NamedSegment {
  id: string;
  name: string;
  description: string | null;
  scope: SegmentScope;
  session_id: string | null;
  project_id: string | null;
  params: SegmentBackendParams;
  version: number;
  created_by: string | null;
  created_at: string;
  updated_at: string;
}

const segmentsKey = (sessionId: string) =>
  ["sessions", "detail", sessionId, "segments"] as const;

async function fetchSegments(
  sessionId: string,
  signal?: AbortSignal,
): Promise<NamedSegment[]> {
  const res = await fetch(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/segments`,
    { signal, cache: "no-store" },
  );
  if (!res.ok) throw new Error(`segments ${res.status}`);
  return (await res.json()) as NamedSegment[];
}

export function useSegments(
  sessionId: string,
  opts: { enabled?: boolean } = {},
) {
  return useQuery<NamedSegment[]>({
    queryKey: segmentsKey(sessionId),
    queryFn: ({ signal }) => fetchSegments(sessionId, signal),
    enabled: opts.enabled ?? Boolean(sessionId),
    staleTime: 30_000,
  });
}

export function useCreateSegment(sessionId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (input: {
      name: string;
      scope: SegmentScope;
      params: SegmentBackendParams;
      description?: string;
    }): Promise<NamedSegment> => {
      const res = await fetch(
        `/api/v1/sessions/${encodeURIComponent(sessionId)}/segments`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(input),
        },
      );
      if (!res.ok) {
        const body = await res.text();
        throw new Error(`create segment ${res.status}: ${body}`);
      }
      return (await res.json()) as NamedSegment;
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: segmentsKey(sessionId) });
    },
  });
}

export interface SegmentRevision {
  version: number;
  name: string;
  params: SegmentBackendParams;
  updated_by: string | null;
  updated_at: string;
}

export function usePatchSegment(sessionId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (input: {
      segmentId: string;
      name?: string;
      description?: string;
      params?: SegmentBackendParams;
    }): Promise<NamedSegment> => {
      const { segmentId, ...body } = input;
      const res = await fetch(
        `/api/v1/segments/${encodeURIComponent(segmentId)}`,
        {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
      );
      if (!res.ok) {
        throw new Error(`patch segment ${res.status}: ${await res.text()}`);
      }
      return (await res.json()) as NamedSegment;
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: segmentsKey(sessionId) });
      void qc.invalidateQueries({ queryKey: ["segments", "revisions"] });
    },
  });
}

export function useSegmentRevisions(
  segmentId: string,
  opts: { enabled?: boolean } = {},
) {
  return useQuery<SegmentRevision[]>({
    queryKey: ["segments", "revisions", segmentId],
    queryFn: async ({ signal }) => {
      const res = await fetch(
        `/api/v1/segments/${encodeURIComponent(segmentId)}/revisions`,
        { signal, cache: "no-store" },
      );
      if (!res.ok) throw new Error(`revisions ${res.status}`);
      return (await res.json()) as SegmentRevision[];
    },
    enabled: opts.enabled ?? Boolean(segmentId),
    staleTime: 15_000,
  });
}

export function useDeleteSegment(sessionId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (segmentId: string): Promise<void> => {
      const res = await fetch(
        `/api/v1/segments/${encodeURIComponent(segmentId)}`,
        { method: "DELETE" },
      );
      if (!res.ok && res.status !== 404) {
        throw new Error(`delete segment ${res.status}`);
      }
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: segmentsKey(sessionId) });
    },
  });
}

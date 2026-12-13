"use client";

/**
 * T-F-45 — Hook annotations (CRUD) pour TimelineChart + page dédiée.
 *
 * Backend Phase 3 endpoint /annotations (GET/POST/DELETE). Schéma cible :
 *   { items: [{ id, day, label, kind, note? }] }
 *
 * Si endpoint absent on retombe sur { items: [] } silencieusement (l'UI
 * d'ajout reste dispo mais POST renverra une erreur explicite à l'user).
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { queryKeys } from "@/lib/queryKeys";

export type AnnotationKind = "release" | "incident" | "campaign" | "note";

export interface Annotation {
  id: string;
  day: string;
  label: string;
  kind: AnnotationKind;
  note?: string;
}

export interface AnnotationsResponse {
  items: Annotation[];
  unavailable?: true;
}

const KEY = "annotations" as const;

function url(sessionId: string, suffix = "") {
  return `/api/v1/sessions/${encodeURIComponent(sessionId)}/annotations${suffix}`;
}

export function useAnnotations(sessionId: string) {
  return useQuery<AnnotationsResponse>({
    queryKey: [...queryKeys.sessions.detail(sessionId), KEY],
    queryFn: async ({ signal }) => {
      try {
        const res = await fetch(url(sessionId), { signal, cache: "no-store" });
        if (!res.ok) return { items: [], unavailable: true };
        return (await res.json()) as AnnotationsResponse;
      } catch {
        return { items: [], unavailable: true };
      }
    },
    enabled: Boolean(sessionId),
    staleTime: 60_000,
    retry: false,
  });
}

export function useCreateAnnotation(sessionId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (input: Omit<Annotation, "id">) => {
      const res = await fetch(url(sessionId), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(input),
      });
      if (!res.ok) {
        throw new Error(`Création annotation impossible (HTTP ${res.status}).`);
      }
      return (await res.json()) as Annotation;
    },
    onSuccess: () => {
      qc.invalidateQueries({
        queryKey: [...queryKeys.sessions.detail(sessionId), KEY],
      });
    },
  });
}

export function useDeleteAnnotation(sessionId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const res = await fetch(url(sessionId, `/${encodeURIComponent(id)}`), {
        method: "DELETE",
      });
      if (!res.ok) {
        throw new Error(`Suppression annotation impossible (HTTP ${res.status}).`);
      }
    },
    onSuccess: () => {
      qc.invalidateQueries({
        queryKey: [...queryKeys.sessions.detail(sessionId), KEY],
      });
    },
  });
}

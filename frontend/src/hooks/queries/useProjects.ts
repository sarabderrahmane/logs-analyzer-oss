"use client";

/**
 * T-F-52 — Hooks Projects (multi-tenancy Phase 4 backend T-B-49).
 *
 * Endpoints prévus :
 *   GET    /api/v1/projects                  → { items: Project[] }
 *   POST   /api/v1/projects                  → Project
 *   GET    /api/v1/projects/{slug}           → Project
 *   PATCH  /api/v1/projects/{slug}           → Project
 *   DELETE /api/v1/projects/{slug}           → 204
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  type Unavailable,
  fetchJsonOrUnavailable,
  fetchJsonStrict,
  isUnavailable,
} from "@/lib/queries";

export interface Project {
  id: string;
  slug: string;
  name: string;
  domain: string;
  bot_user_agents?: string[];
  sessions_count?: number;
  alerts_count?: number;
  created_at?: string;
}

export function useProjects() {
  return useQuery<{ items: Project[] } | Unavailable>({
    queryKey: ["projects"],
    queryFn: () =>
      fetchJsonOrUnavailable<{ items: Project[] }>("/api/v1/projects"),
    staleTime: 60_000,
    retry: false,
  });
}

export function useProject(slug: string) {
  return useQuery<Project | Unavailable>({
    queryKey: ["projects", slug],
    queryFn: () => fetchJsonOrUnavailable<Project>(`/api/v1/projects/${slug}`),
    enabled: Boolean(slug),
    retry: false,
  });
}

export function useCreateProject() {
  const qc = useQueryClient();
  return useMutation<
    Project,
    Error,
    { name: string; domain: string; bot_user_agents?: string[] }
  >({
    mutationFn: (body) =>
      fetchJsonStrict<Project>("/api/v1/projects", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["projects"] }),
  });
}

export function useDeleteProject() {
  const qc = useQueryClient();
  return useMutation<unknown, Error, { slug: string }>({
    mutationFn: ({ slug }) =>
      fetchJsonStrict(`/api/v1/projects/${encodeURIComponent(slug)}`, {
        method: "DELETE",
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["projects"] });
    },
  });
}

/** @deprecated Utiliser ``isUnavailable`` depuis ``@/lib/queries``. */
export const isProjectsUnavailable = isUnavailable;

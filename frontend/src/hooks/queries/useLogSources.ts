"use client";

/**
 * T-B-57 / T-B-58 — Log sources distantes (S3 / SFTP / GCS / HTTP /
 * Cloudflare Logpush). Couples le router backend ``api/log_sources.py``
 * au frontend, scopé au projet courant.
 *
 * Endpoints :
 *   GET    /api/v1/projects/{slug}/log-sources           liste
 *   POST   /api/v1/projects/{slug}/log-sources           création
 *   POST   /api/v1/log-sources/{id}/trigger              pull immédiat
 *   DELETE /api/v1/log-sources/{id}                      suppression
 *
 * La config (credentials, bucket, etc.) est chiffrée côté backend ; le
 * frontend ne reçoit jamais les secrets en clair — seulement
 * ``config_keys`` (liste des champs présents).
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  type Unavailable,
  fetchJsonOrUnavailable,
  fetchJsonStrict,
} from "@/lib/queries";

export type LogSourceKind =
  | "s3"
  | "sftp"
  | "gcs"
  | "az"
  | "http"
  | "cloudflare_logpush";

export interface LogSource {
  id: string;
  project_id: string;
  kind: LogSourceKind;
  name: string;
  enabled: boolean;
  default_session_id: string | null;
  cursor: string | null;
  last_run_at: string | null;
  last_error: string | null;
  created_at: string;
  updated_at: string;
  config_keys: string[];
}

export interface LogSourceCreate {
  kind: LogSourceKind;
  name: string;
  config: Record<string, unknown>;
  default_session_id?: string | null;
  enabled?: boolean;
}

export interface LogSourceTriggered {
  source_id: string;
  task_id: string | null;
}

const KEY = (slug: string) => ["projects", slug, "log-sources"] as const;

export function useLogSources(projectSlug: string) {
  return useQuery<LogSource[] | Unavailable>({
    queryKey: KEY(projectSlug),
    queryFn: () =>
      fetchJsonOrUnavailable<LogSource[]>(
        `/api/v1/projects/${encodeURIComponent(projectSlug)}/log-sources`,
      ),
    enabled: Boolean(projectSlug),
    staleTime: 30_000,
    retry: false,
  });
}

export function useCreateLogSource(projectSlug: string) {
  const qc = useQueryClient();
  return useMutation<LogSource, Error, LogSourceCreate>({
    mutationFn: (body) =>
      fetchJsonStrict<LogSource>(
        `/api/v1/projects/${encodeURIComponent(projectSlug)}/log-sources`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
      ),
    onSuccess: () => qc.invalidateQueries({ queryKey: KEY(projectSlug) }),
  });
}

export function useTriggerLogSource(projectSlug: string) {
  const qc = useQueryClient();
  return useMutation<LogSourceTriggered, Error, string>({
    mutationFn: (sourceId) =>
      fetchJsonStrict<LogSourceTriggered>(
        `/api/v1/log-sources/${encodeURIComponent(sourceId)}/trigger`,
        { method: "POST" },
      ),
    // Le trigger ne change pas la liste immédiatement (la task tourne en
    // arrière-plan), mais ``last_run_at`` et ``cursor`` changeront après
    // exécution. On invalide pour refetch dans 30s via staleTime.
    onSuccess: () => qc.invalidateQueries({ queryKey: KEY(projectSlug) }),
  });
}

export function useDeleteLogSource(projectSlug: string) {
  const qc = useQueryClient();
  return useMutation<void, Error, string>({
    mutationFn: async (sourceId) => {
      await fetchJsonStrict(
        `/api/v1/log-sources/${encodeURIComponent(sourceId)}`,
        { method: "DELETE" },
      );
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: KEY(projectSlug) }),
  });
}

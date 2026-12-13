"use client";

/**
 * Hooks pour les exports planifiés (P4 — cron-based).
 *
 * Endpoints (cf backend api/export_schedules.py) :
 *   GET    /api/v1/sessions/{sid}/export-schedules
 *   POST   /api/v1/sessions/{sid}/export-schedules
 *   PATCH  /api/v1/sessions/{sid}/export-schedules/{id}
 *   DELETE /api/v1/sessions/{sid}/export-schedules/{id}
 *
 * Si l'endpoint répond 404 (feature absente ou migration meta non
 * appliquée), on retourne ``{ unavailable: true }`` pour que l'UI
 * affiche un état dégradé propre — même pattern que `useAlerts`.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  type Unavailable,
  fetchJsonOrUnavailable,
  fetchJsonStrict,
  isUnavailable,
} from "@/lib/queries";

export type ExportResource =
  | "top-urls"
  | "by-template"
  | "orphans"
  | "stale"
  | "sample-hits";

export type ExportFormat = "csv" | "xlsx" | "json" | "parquet";

export interface ExportSchedule {
  id: string;
  session_id: string;
  cron: string;
  resource: ExportResource;
  fmt: ExportFormat;
  params: Record<string, unknown>;
  enabled: boolean;
  last_run_at: string | null;
  last_job_id: string | null;
  next_run_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ExportScheduleCreate {
  cron: string;
  resource: ExportResource;
  fmt: ExportFormat;
  params?: Record<string, unknown>;
  enabled?: boolean;
}

export interface ExportSchedulePatch {
  cron?: string;
  params?: Record<string, unknown>;
  enabled?: boolean;
}

export function useExportSchedules(sessionId: string) {
  return useQuery<ExportSchedule[] | Unavailable>({
    queryKey: ["export-schedules", sessionId],
    queryFn: () =>
      fetchJsonOrUnavailable<ExportSchedule[]>(
        `/api/v1/sessions/${encodeURIComponent(sessionId)}/export-schedules`,
      ),
    enabled: Boolean(sessionId),
    staleTime: 30_000,
    retry: false,
  });
}

export function useCreateExportSchedule(sessionId: string) {
  const qc = useQueryClient();
  return useMutation<ExportSchedule, Error, ExportScheduleCreate>({
    mutationFn: (body) =>
      fetchJsonStrict<ExportSchedule>(
        `/api/v1/sessions/${encodeURIComponent(sessionId)}/export-schedules`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
      ),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["export-schedules", sessionId] });
    },
  });
}

export function useUpdateExportSchedule(sessionId: string) {
  const qc = useQueryClient();
  return useMutation<
    ExportSchedule,
    Error,
    { id: string; patch: ExportSchedulePatch }
  >({
    mutationFn: ({ id, patch }) =>
      fetchJsonStrict<ExportSchedule>(
        `/api/v1/sessions/${encodeURIComponent(sessionId)}/export-schedules/${encodeURIComponent(id)}`,
        {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(patch),
        },
      ),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["export-schedules", sessionId] });
    },
  });
}

export function useDeleteExportSchedule(sessionId: string) {
  const qc = useQueryClient();
  return useMutation<unknown, Error, string>({
    mutationFn: (id) =>
      fetchJsonStrict(
        `/api/v1/sessions/${encodeURIComponent(sessionId)}/export-schedules/${encodeURIComponent(id)}`,
        { method: "DELETE" },
      ),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["export-schedules", sessionId] });
    },
  });
}

/** @deprecated Utiliser ``isUnavailable`` depuis ``@/lib/queries``. */
export const isExportSchedulesUnavailable = isUnavailable;

export const EXPORT_RESOURCE_OPTIONS: {
  value: ExportResource;
  label: string;
  description: string;
}[] = [
  {
    value: "top-urls",
    label: "Top URLs crawlées",
    description: "URLs avec leur volume de hits, sortable.",
  },
  {
    value: "by-template",
    label: "Hits par template",
    description: "Agrégation par page_template.",
  },
  {
    value: "orphans",
    label: "URLs orphelines",
    description: "URLs crawlées mais absentes du sitemap.",
  },
  {
    value: "stale",
    label: "URLs stale",
    description: "URLs sans hit depuis ≥ min_days jours.",
  },
  {
    value: "sample-hits",
    label: "Échantillon de hits",
    description: "Hits bruts pour inspection / debug parsing.",
  },
];

export const EXPORT_FORMAT_OPTIONS: { value: ExportFormat; label: string }[] = [
  { value: "csv", label: "CSV" },
  { value: "xlsx", label: "Excel (XLSX)" },
  { value: "json", label: "JSON" },
  { value: "parquet", label: "Parquet" },
];

export const CRON_PRESETS: { value: string; label: string }[] = [
  { value: "0 * * * *", label: "Toutes les heures (à l'heure pile)" },
  { value: "0 6 * * *", label: "Tous les jours à 06:00" },
  { value: "0 6 * * 1", label: "Tous les lundis à 06:00" },
  { value: "0 6 1 * *", label: "Le 1er de chaque mois à 06:00" },
  { value: "*/15 * * * *", label: "Toutes les 15 minutes" },
];

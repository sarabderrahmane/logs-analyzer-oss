"use client";

/**
 * Phase 6.3 — Hook complétude temporelle des logs.
 *
 * `GET /sessions/{id}/coverage` : jours manquants et jours à couverture
 * horaire partielle entre le premier et le dernier hit. Un trou de
 * collecte fausse silencieusement timelines, KPI et comparaisons.
 *
 * États non-200 distingués :
 *   - 409 → la session n'a pas encore de hits (state "no-hits") ;
 *   - autre erreur / réseau → state "unavailable" (UI dégradée).
 */
import { useQuery } from "@tanstack/react-query";

import { queryKeys } from "@/lib/queryKeys";

export interface PartialDay {
  date: string;
  hours_present: number;
  missing_hours: number[];
}

/** Étape 3 — jour concentrant des hits dupliqués. */
export interface DuplicateDay {
  date: string;
  duplicate_hits: number;
}

/** Étape 3 — couverture d'un vhost sur sa propre fenêtre. */
export interface HostCoverage {
  host: string;
  hits: number;
  days_present: number;
  days_expected: number;
  first_day: string;
  last_day: string;
}

/** Étape 4 — retard d'arrivée d'un fichier ingéré. */
export interface ArrivalLagFile {
  file_name: string;
  window_end: string;
  ingested_at: string;
  lag_hours: number;
  parsed_hits: number;
}

/** Étape 4 — fraîcheur de la collecte (retard d'arrivée des logs). */
export interface ArrivalLag {
  files_measured: number;
  median_lag_hours: number;
  p90_lag_hours: number;
  max_lag_hours: number;
  late_threshold_hours: number;
  late_files: number;
  late_pct: number;
  most_recent_event: string;
  most_recent_ingest: string;
  files: ArrivalLagFile[];
  files_truncated: boolean;
}

/** Étape 5 — un format de log détecté sur la session. */
export interface FormatUsage {
  detected_format: string;
  files: number;
  parsed_hits: number;
  first_ingest: string;
  last_ingest: string;
}

/** Étape 5 — fichier au taux de rejet anormalement élevé. */
export interface RejectionFile {
  file_name: string;
  detected_format: string;
  rejected_lines: number;
  total_lines: number;
  rejected_pct: number;
  ingested_at: string;
}

/** Étape 5 — dérive de format des logs. */
export interface FormatDrift {
  formats: FormatUsage[];
  multiple_formats: boolean;
  rejection_threshold_pct: number;
  high_rejection_files: RejectionFile[];
  overall_rejected_pct: number;
  files_measured: number;
}

export interface CoverageReport {
  window_start: string;
  window_end: string;
  days_expected: number;
  days_present: number;
  day_coverage_pct: number;
  missing_days: string[];
  missing_days_truncated: boolean;
  partial_days: PartialDay[];
  partial_days_truncated: boolean;
  duplicate_hits: number;
  duplicate_pct: number;
  duplicate_days: DuplicateDay[];
  hosts: HostCoverage[];
  hosts_truncated: boolean;
  arrival_lag: ArrivalLag | null;
  format_drift: FormatDrift | null;
}

export interface CoverageResult {
  state: "ok" | "no-hits" | "unavailable";
  report?: CoverageReport;
}

const KEY = "coverage" as const;

async function fetchCoverage(
  sessionId: string,
  signal?: AbortSignal,
): Promise<CoverageResult> {
  try {
    const res = await fetch(
      `/api/v1/sessions/${encodeURIComponent(sessionId)}/coverage`,
      { signal, cache: "no-store" },
    );
    if (res.status === 409) return { state: "no-hits" };
    if (!res.ok) return { state: "unavailable" };
    return { state: "ok", report: (await res.json()) as CoverageReport };
  } catch {
    return { state: "unavailable" };
  }
}

export function useCoverage(sessionId: string) {
  return useQuery<CoverageResult>({
    queryKey: [...queryKeys.sessions.detail(sessionId), KEY],
    queryFn: ({ signal }) => fetchCoverage(sessionId, signal),
    enabled: Boolean(sessionId),
    staleTime: 60_000,
    retry: false,
  });
}

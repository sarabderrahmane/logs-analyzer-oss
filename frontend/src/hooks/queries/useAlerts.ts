"use client";

/**
 * Phase F — Hooks Alerts.
 *
 * Endpoints :
 *   GET    /api/v1/alerts                  → { items: AlertRule[] }
 *   POST   /api/v1/alerts                  → AlertRule
 *   GET    /api/v1/alerts/{id}             → { rule, triggers }
 *   PATCH  /api/v1/alerts/{id}             → AlertRule
 *   DELETE /api/v1/alerts/{id}             → 204
 *   GET    /api/v1/alerts/{id}/triggers    → AlertTrigger[]
 *   POST   /api/v1/alerts/{id}/evaluate    → EvaluateResponse
 *
 * Si endpoint absent (404 sur la liste) → unavailable.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  type Unavailable,
  fetchJsonOrUnavailable,
  fetchJsonStrict,
  isUnavailable,
} from "@/lib/queries";

export type AlertKind =
  | "no_new_logs_h"
  | "no_googlebot_h"
  | "googlebot_5xx_pct"
  | "crawl_log_mismatch_pct"
  | "googlebot_crawl_anomaly";

export interface AlertRule {
  id: string;
  project_id: string | null;
  target_session_id: string | null;
  name: string;
  kind: AlertKind | string;
  threshold: number;
  window_hours: number;
  min_sample_size: number;
  webhook_url: string | null;
  webhook_id: string | null;
  enabled: boolean;
  cooldown_minutes: number;
  last_evaluated_at: string | null;
  last_value: number | null;
  last_triggered_at: string | null;
  // Phase 6.4 — état et workflow d'accusé/résolution.
  last_state?: "ok" | "firing";
  acked_at?: string | null;
  acked_by?: string | null;
  resolved_at?: string | null;
  resolved_by?: string | null;
  // Phase 6.4 étape 3 — périmètre restreint à un segment nommé.
  segment_id?: string | null;
  created_at: string;
  updated_at: string;
}

export interface AlertTrigger {
  id: string;
  rule_id: string;
  fired_at: string;
  value: number | null;
  payload: Record<string, unknown>;
  delivery_status: string | null;
}

export interface AlertEvaluateResponse {
  rule_id: string;
  triggered: boolean;
  value: number | null;
  sample_size: number;
  reason: string;
  payload: Record<string, unknown>;
  delivered: boolean;
  delivery_status: string | null;
}

export function useAlerts() {
  return useQuery<{ items: AlertRule[] } | Unavailable>({
    queryKey: ["alerts"],
    queryFn: () =>
      fetchJsonOrUnavailable<{ items: AlertRule[] }>("/api/v1/alerts"),
    staleTime: 30_000,
    retry: false,
  });
}

export function useAlertDetail(id: string) {
  return useQuery<{ rule: AlertRule; triggers: AlertTrigger[] } | Unavailable>({
    queryKey: ["alerts", "detail", id],
    queryFn: () =>
      fetchJsonOrUnavailable<{ rule: AlertRule; triggers: AlertTrigger[] }>(
        `/api/v1/alerts/${id}`,
      ),
    enabled: Boolean(id),
    retry: false,
  });
}

export function useAlertTriggers(id: string) {
  return useQuery<AlertTrigger[] | Unavailable>({
    queryKey: ["alerts", "triggers", id],
    queryFn: () =>
      fetchJsonOrUnavailable<AlertTrigger[]>(`/api/v1/alerts/${id}/triggers`),
    enabled: Boolean(id),
    retry: false,
  });
}

export function useCreateAlert() {
  const qc = useQueryClient();
  return useMutation<AlertRule, Error, Partial<AlertRule>>({
    mutationFn: (body) =>
      fetchJsonStrict<AlertRule>("/api/v1/alerts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["alerts"] });
    },
  });
}

export function useUpdateAlert(id: string) {
  const qc = useQueryClient();
  return useMutation<AlertRule, Error, Partial<AlertRule>>({
    mutationFn: (body) =>
      fetchJsonStrict<AlertRule>(`/api/v1/alerts/${id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["alerts"] });
    },
  });
}

export function useDeleteAlert() {
  const qc = useQueryClient();
  return useMutation<unknown, Error, string>({
    mutationFn: (id) =>
      fetchJsonStrict(`/api/v1/alerts/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["alerts"] });
    },
  });
}

export function useEvaluateAlert() {
  const qc = useQueryClient();
  return useMutation<AlertEvaluateResponse, Error, string>({
    mutationFn: (id) =>
      fetchJsonStrict<AlertEvaluateResponse>(`/api/v1/alerts/${id}/evaluate`, {
        method: "POST",
      }),
    onSuccess: (_, id) => {
      qc.invalidateQueries({ queryKey: ["alerts"] });
      qc.invalidateQueries({ queryKey: ["alerts", "detail", id] });
      qc.invalidateQueries({ queryKey: ["alerts", "triggers", id] });
    },
  });
}

/**
 * Phase 6.4 — accusé / résolution. ``action`` détermine la route :
 * ack (POST) / unack (DELETE) / resolve (POST).
 */
export function useAlertAck() {
  const qc = useQueryClient();
  return useMutation<
    AlertRule,
    Error,
    { id: string; action: "ack" | "unack" | "resolve" }
  >({
    mutationFn: ({ id, action }) =>
      fetchJsonStrict<AlertRule>(`/api/v1/alerts/${id}/${action === "resolve" ? "resolve" : "ack"}`, {
        method: action === "unack" ? "DELETE" : "POST",
      }),
    onSuccess: (_, { id }) => {
      qc.invalidateQueries({ queryKey: ["alerts"] });
      qc.invalidateQueries({ queryKey: ["alerts", "detail", id] });
    },
  });
}

/** @deprecated Utiliser ``isUnavailable`` depuis ``@/lib/queries``. */
export const isAlertsUnavailable = isUnavailable;

export const ALERT_KIND_OPTIONS: { value: AlertKind; label: string; description: string }[] = [
  {
    value: "no_new_logs_h",
    label: "Aucun nouveau log",
    description: "Déclenche si aucun hit log dans la fenêtre.",
  },
  {
    value: "no_googlebot_h",
    label: "Aucun hit Googlebot",
    description: "Déclenche si Googlebot n'a rien crawlé pendant la fenêtre.",
  },
  {
    value: "googlebot_5xx_pct",
    label: "% 5xx Googlebot",
    description: "Déclenche si le % de 5xx Googlebot dépasse le seuil.",
  },
  {
    value: "crawl_log_mismatch_pct",
    label: "% mismatch crawl/log",
    description: "% URLs crawlées sans hit Googlebot supérieur au seuil.",
  },
  {
    value: "googlebot_crawl_anomaly",
    label: "Anomalie de crawl (baseline)",
    description:
      "Déclenche si le crawl Googlebot du jour chute d'au moins N écarts-types sous la moyenne des mêmes jours de semaine passés. Le seuil est un nombre d'écarts-types (z-score), ex. 2.",
  },
];

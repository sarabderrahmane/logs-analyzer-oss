import type { SavedView } from "@/hooks/queries/useSavedViews";
import { queryStateToParams } from "@/lib/queryBuilder/types";
import type { BackendParams, QueryState } from "@/lib/queryBuilder/types";

/**
 * Clés décrivant le PÉRIMÈTRE de données d'un segment — alignées sur
 * ALLOWED_PARAM_KEYS du backend (api/segments.py, phase 6.1).
 */
export const SEGMENT_SCOPE_KEYS = [
  "bot_family",
  "status_min",
  "status_max",
  "section",
  "url_glob",
  "url_regex",
  "template",
  "template_glob",
  "template_regex",
  "indexable",
  "host",
  // Phase 6.2 étape 2 — filtre sur une métrique externe (url_metrics),
  // expression « nom op valeur » (marge>=50, categorie=peinture).
  "metric_filter",
] as const;

export const SEGMENT_QUERY_KEYS = [
  ...SEGMENT_SCOPE_KEYS,
  // Phase 6.1 étape 3 — référence à un segment nommé, résolue côté
  // serveur (?segment_id=). Propagée de l'URL vers les appels API pour
  // que l'UI suive un segment « vivant » (modifié = résultats à jour),
  // jamais persistée dans un segment (hors SEGMENT_SCOPE_KEYS).
  "segment_id",
  "sort",
  "page",
  "per_page",
] as const;

export type SegmentQueryKey = (typeof SEGMENT_QUERY_KEYS)[number];
export type SegmentBackendParams = Partial<Record<SegmentQueryKey, string | number>>;

/**
 * Réduit des params aux seules clés de périmètre (sans tri/pagination) —
 * c'est ce qui se persiste dans un segment nommé.
 */
export function segmentScopeParams(
  params: SegmentBackendParams,
): SegmentBackendParams {
  const out: SegmentBackendParams = {};
  for (const key of SEGMENT_SCOPE_KEYS) {
    const value = params[key];
    if (value !== undefined && value !== "") out[key] = value;
  }
  return out;
}

/**
 * Phase 6.1 (Data Explorer) — projette un `QueryState` visuel sur les
 * seules clés de périmètre persistables dans un segment nommé. Les
 * dimensions sans équivalent backend (depth/ttfb/hits, OR de groupes)
 * sont naturellement absentes de `queryStateToParams` et donc écartées.
 */
export function queryStateToSegmentScope(
  state: QueryState,
): SegmentBackendParams {
  const params = queryStateToParams(state);
  const out: SegmentBackendParams = {};
  for (const key of SEGMENT_SCOPE_KEYS) {
    const raw = params[key];
    const value = Array.isArray(raw) ? raw.join(",") : raw;
    if (value !== undefined && value !== "") out[key] = value;
  }
  return out;
}

export interface SavedSegmentParams {
  queryState?: QueryState;
  backendParams: SegmentBackendParams;
  description?: string;
  scope?: "session" | "global";
  kind?: "segment" | "view";
  version?: number;
}

export function savedViewParams(params: SavedView["params"]): SavedSegmentParams {
  const raw = (params ?? {}) as Record<string, unknown>;
  return {
    queryState: raw.queryState as QueryState | undefined,
    backendParams: normalizeBackendParams(raw.backendParams),
    description: typeof raw.description === "string" ? raw.description : undefined,
    scope: raw.scope === "global" ? "global" : "session",
    kind: raw.kind === "view" ? "view" : "segment",
    version: typeof raw.version === "number" ? raw.version : undefined,
  };
}

export function segmentParamSummary(params: BackendParams | SegmentBackendParams): string {
  const parts: string[] = [];
  if (params.bot_family) parts.push(String(params.bot_family));
  if (params.status_min || params.status_max) {
    const min = params.status_min ? String(params.status_min) : "*";
    const max = params.status_max ? String(params.status_max) : "*";
    parts.push(min === max ? `HTTP ${min}` : `HTTP ${min}-${max}`);
  }
  if (params.section) parts.push(`section ${params.section}`);
  if (params.template) parts.push(`tpl ${params.template}`);
  if (params.template_glob) parts.push(`tpl ${params.template_glob}`);
  if (params.url_glob) parts.push(String(params.url_glob));
  if (params.url_regex) parts.push("regex URL");
  if (params.template_regex) parts.push("regex template");
  if ("host" in params && params.host) parts.push(`host ${params.host}`);
  if ("metric_filter" in params && params.metric_filter) {
    parts.push(String(params.metric_filter));
  }
  return parts.join(" - ");
}

export function segmentParamsFromSearch(
  searchParams: Record<string, string | string[] | undefined>,
): SegmentBackendParams {
  const out: SegmentBackendParams = {};
  for (const key of SEGMENT_QUERY_KEYS) {
    const raw = searchParams[key];
    const value = Array.isArray(raw) ? raw[0] : raw;
    if (value !== undefined && value !== "") out[key] = value;
  }
  return out;
}

export function segmentParamsToSearchParams(
  params: SegmentBackendParams,
): URLSearchParams {
  const qs = new URLSearchParams();
  for (const key of SEGMENT_QUERY_KEYS) {
    const value = params[key];
    if (value !== undefined && value !== "") qs.set(key, String(value));
  }
  return qs;
}

export function hasSegmentParams(params: SegmentBackendParams): boolean {
  return Object.keys(params).length > 0;
}

function normalizeBackendParams(value: unknown): SegmentBackendParams {
  if (!value || typeof value !== "object") return {};
  const out: SegmentBackendParams = {};
  for (const [key, raw] of Object.entries(value as Record<string, unknown>)) {
    if (!SEGMENT_QUERY_KEYS.includes(key as SegmentQueryKey)) continue;
    if (typeof raw === "string" || typeof raw === "number") {
      out[key as SegmentQueryKey] = raw;
    }
  }
  return out;
}

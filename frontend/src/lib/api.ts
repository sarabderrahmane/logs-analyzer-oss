/**
 * Client API logs-analyzer (T-F-05).
 *
 * Stratégie d'URL :
 * - Côté **client** (browser, CSR) : on utilise des paths relatifs `/api/...`
 *   qui passent par le rewrite défini dans `next.config.ts`. Aucune
 *   variable d'env exposée au browser n'est nécessaire.
 * - Côté **serveur** (RSC, route handlers, Server Actions) : on utilise
 *   `BACKEND_URL` (privée Next.js) directement. Évite de faire un round-trip
 *   browser → Next → backend pour les fetch SSR.
 *
 * `fetchJson` détecte automatiquement le contexte via `typeof window`.
 */

import { handleAuthFailure } from "./auth";
import { uploadFile } from "./uploader";
import {
  segmentParamsToSearchParams,
  type SegmentBackendParams,
} from "./segments";

const SERVER_BASE = process.env.BACKEND_URL ?? "http://localhost:8990";

function apiUrl(path: string): string {
  if (typeof window === "undefined") {
    // Server-side : direct vers le backend (in-network ou localhost)
    return `${SERVER_BASE}${path}`;
  }
  // Browser : path relatif, géré par le proxy BFF /api/[...path] qui
  // injecte le Bearer depuis le cookie HttpOnly.
  return path;
}

// ---------------------------------------------------------------------------
// Auth SSR — injection du Bearer pour les fetchs RSC
// ---------------------------------------------------------------------------

/**
 * Getter du token d'access côté serveur, injecté au boot par
 * ``src/instrumentation.ts`` (lecture du cookie via ``next/headers``).
 * L'injection évite d'importer ``next/headers`` ici : api.ts est aussi
 * bundlé côté client, où cet import est un build error Next.
 *
 * Stocké sur ``globalThis`` (registre ``Symbol.for``) et PAS dans une
 * variable module : instrumentation.ts est bundlé séparément des pages
 * par Next, une variable module n'y serait pas partagée.
 */
type ServerTokenGetter = () => Promise<string | null>;
const SERVER_TOKEN_GETTER_KEY = Symbol.for("logs-analyzer.serverAuthTokenGetter");

export function setServerAuthTokenGetter(getter: ServerTokenGetter): void {
  (globalThis as Record<symbol, unknown>)[SERVER_TOKEN_GETTER_KEY] = getter;
}

async function serverBearer(): Promise<string | null> {
  if (typeof window !== "undefined") return null;
  const getter = (globalThis as Record<symbol, unknown>)[SERVER_TOKEN_GETTER_KEY] as
    | ServerTokenGetter
    | undefined;
  if (!getter) return null;
  return getter();
}

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

export interface Session {
  id: string;
  label: string;
  site_url: string;
  status: string;
  created_at: string;
  updated_at: string;
  file_name: string | null;
  window_start: string | null;
  window_end: string | null;
  total_hits: number | null;
  googlebot_hits: number | null;
  ai_bot_hits: number | null;
  spoofed_hits: number | null;
  error: string | null;
  project_id?: string | null;
  // Phase 1 — auto-crawl CrawlObserver
  crawlobserver_session_id?: string | null;
  crawlobserver_status?: string | null;
  // Phase 2 / 3 — Google integrations
  gsc_property?: string | null;
  ga4_property_id?: string | null;
}

export async function triggerAutoCrawl(
  id: string,
): Promise<{
  triggered: boolean;
  remote_session_id?: string;
  remote_status?: string;
  crawlobserver_status?: string | null;
}> {
  return fetchJson(`/api/v1/sessions/${id}/auto-crawl`, { method: "POST" });
}

export interface BotRow {
  bot_family: string;
  hits: number;
  verified: number;
  spoofed: number;
  /** Phase 3.1 — hits dont l'authenticité n'a pas pu être tranchée
   * (timeout DNS, IP privée, ranges non chargées). */
  inconclusive?: number;
  avg_response_ms: number;
}

export interface WasteBreakdown {
  total: number;
  hits_4xx: number;
  hits_5xx: number;
  hits_3xx: number;
  hits_noindex: number;
  hits_with_params: number;
  hits_static: number;
  pct_4xx: number;
  pct_5xx: number;
  pct_3xx: number;
  pct_noindex: number;
  pct_with_params: number;
  pct_static: number;
  waste_pct: number;
}

export interface FrequencyBuckets {
  bucket_24_plus: number;
  bucket_15_to_23: number;
  bucket_8_to_14: number;
  bucket_1_to_7: number;
}

export interface TimelineRow {
  day: string;
  hits: number;
}

export interface TopUrlRow {
  url_path: string;
  hits: number;
  days_crawled: number;
  last_seen?: string | null;
  template?: string | null;
  indexable?: boolean | null;
}

export interface DashboardSummary {
  bots: BotRow[];
  waste: WasteBreakdown;
  timeline: TimelineRow[];
  frequency: FrequencyBuckets;
  top_urls: TopUrlRow[];
}

export interface SegmentSummary {
  total_hits: number;
  unique_urls: number;
  unique_ips: number;
  googlebot_hits: number;
  avg_response_ms: number | null;
  p50_response_ms: number | null;
  p95_response_ms: number | null;
  window_start: string | null;
  window_end: string | null;
  status: {
    http_2xx: number;
    http_3xx: number;
    http_4xx: number;
    http_5xx: number;
    other: number;
  };
  top_templates: Array<{
    template: string;
    hits: number;
    urls: number;
    avg_ttfb_ms: number | null;
  }>;
}

/** T-B-10 — Réponse de POST /upload (202 Accepted). */
export interface UploadAccepted {
  job_id: string;
  session_id: string;
  file_name: string;
  size_bytes: number;
  state: "queued";
  poll_url: string;
  stream_url: string;
}

export type ExportFormat = "csv" | "xlsx" | "json" | "parquet";
export type ExportResource =
  | "top-urls"
  | "by-template"
  | "orphans"
  | "stale"
  | "sample-hits";

export interface ExportJobAccepted {
  job_id: string;
  session_id: string;
  resource: ExportResource;
  format: ExportFormat;
  file_name: string;
  state: "queued";
  poll_url: string;
  stream_url: string;
  download_url: string;
}

/** T-B-18 — Réponse paginée générique. */
export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  per_page: number;
  pages: number;
  has_next: boolean;
  has_prev: boolean;
}

/** T-B-10 — Job state retourné par GET /api/v1/jobs/{id}. */
export interface Job {
  id: string;
  session_id: string | null;
  kind: string;
  state: "queued" | "running" | "done" | "failed";
  progress_pct: number;
  hits_processed: number;
  error: string | null;
  file_name: string | null;
  file_path: string | null;
  created_at: string;
  updated_at: string;
}

// ---------------------------------------------------------------------------
// fetch wrapper
// ---------------------------------------------------------------------------

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const url = apiUrl(path);
  const headers = new Headers({ "Content-Type": "application/json" });
  new Headers(init?.headers).forEach((value, key) => headers.set(key, value));
  // SSR : Bearer depuis le cookie HttpOnly de la requête entrante (getter
  // injecté par instrumentation.ts). Browser : rien à faire, le proxy BFF
  // /api/[...path] injecte le Bearer et gère le refresh côté serveur.
  const token = await serverBearer();
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const res = await fetch(url, { ...init, headers, cache: "no-store" });
  // Le proxy BFF a déjà tenté le refresh — un 401 résiduel côté browser
  // signifie session terminée.
  if (res.status === 401) {
    handleAuthFailure();
  }
  if (!res.ok) {
    throw new Error(`${res.status} ${path}: ${await res.text()}`);
  }
  return res.json() as Promise<T>;
}

// ---------------------------------------------------------------------------
// Sessions
// ---------------------------------------------------------------------------

/**
 * T-B-18 — Liste paginée. Default per_page=50, sort=created_at:desc.
 */
export async function listSessions(opts: {
  page?: number;
  per_page?: number;
  sort?: string;
} = {}): Promise<Page<Session>> {
  const params = new URLSearchParams();
  if (opts.page) params.set("page", String(opts.page));
  if (opts.per_page) params.set("per_page", String(opts.per_page));
  if (opts.sort) params.set("sort", opts.sort);
  const q = params.toString() ? `?${params.toString()}` : "";
  return fetchJson<Page<Session>>(`/api/v1/sessions${q}`);
}

export async function getSession(id: string): Promise<Session> {
  return fetchJson<Session>(`/api/v1/sessions/${id}`);
}

export async function createSession(payload: {
  label: string;
  site_url: string;
}): Promise<Session> {
  return fetchJson<Session>("/api/v1/sessions", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function deleteSession(id: string): Promise<void> {
  const res = await fetch(apiUrl(`/api/v1/sessions/${id}`), {
    method: "DELETE",
  });
  if (res.status === 401) handleAuthFailure();
  if (!res.ok) throw new Error(`DELETE /api/v1/sessions/${id}: ${res.status}`);
}

// ---------------------------------------------------------------------------
// Analytics
// ---------------------------------------------------------------------------

export async function getStats(id: string) {
  return fetchJson<Record<string, unknown>>(`/api/v1/sessions/${id}/stats`);
}

export async function getBots(
  id: string,
  params: SegmentBackendParams = {},
): Promise<BotRow[]> {
  const qs = segmentParamsToSearchParams(params);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return fetchJson<BotRow[]>(`/api/v1/sessions/${id}/bots${suffix}`);
}

export async function getWaste(
  id: string,
  bot = "googlebot",
  params: SegmentBackendParams = {},
): Promise<WasteBreakdown> {
  const qs = segmentParamsToSearchParams(params);
  qs.set("bot_family", bot);
  return fetchJson<WasteBreakdown>(
    `/api/v1/sessions/${id}/waste?${qs.toString()}`,
  );
}

export async function getTimeline(
  id: string,
  bot?: string,
  params: SegmentBackendParams = {},
): Promise<TimelineRow[]> {
  const qs = segmentParamsToSearchParams(params);
  if (bot) qs.set("bot_family", bot);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return fetchJson<TimelineRow[]>(`/api/v1/sessions/${id}/timeline${suffix}`);
}

export async function getFrequency(
  id: string,
  opts: { botFamily?: string; params?: SegmentBackendParams } = {},
): Promise<FrequencyBuckets> {
  const qs = segmentParamsToSearchParams(opts.params ?? {});
  if (opts.botFamily) qs.set("bot_family", opts.botFamily);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return fetchJson<FrequencyBuckets>(`/api/v1/sessions/${id}/frequency${suffix}`);
}

export async function getDashboardSummary(
  id: string,
): Promise<DashboardSummary> {
  return fetchJson<DashboardSummary>(
    `/api/v1/sessions/${id}/dashboard-summary`,
  );
}

export async function getSegmentSummary(
  id: string,
  params: SegmentBackendParams = {},
): Promise<SegmentSummary> {
  const qs = segmentParamsToSearchParams(params);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return fetchJson<SegmentSummary>(
    `/api/v1/sessions/${id}/segment-summary${suffix}`,
  );
}

/**
 * T-B-18 — Page[T] désormais. `limit` historique → `per_page`.
 */
export async function getTopUrls(
  id: string,
  perPage = 25,
  opts: { page?: number; sort?: string; params?: SegmentBackendParams } = {},
) {
  const params = segmentParamsToSearchParams(opts.params ?? {});
  params.set("per_page", String(perPage));
  if (opts.page) params.set("page", String(opts.page));
  if (opts.sort) params.set("sort", opts.sort);
  return fetchJson<Page<TopUrlRow>>(
    `/api/v1/sessions/${id}/top-urls?${params.toString()}`,
  );
}

export async function createExportJob(
  sessionId: string,
  opts: {
    resource: ExportResource;
    format: ExportFormat;
    params?: Record<string, unknown>;
  },
): Promise<ExportJobAccepted> {
  const qs = new URLSearchParams();
  qs.set("resource", opts.resource);
  qs.set("format", opts.format);
  for (const [key, value] of Object.entries(opts.params ?? {})) {
    if (value === undefined || value === null || value === "") continue;
    if (Array.isArray(value)) {
      for (const item of value) qs.append(key, String(item));
    } else {
      qs.set(key, String(value));
    }
  }
  return fetchJson<ExportJobAccepted>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/exports?${qs.toString()}`,
    { method: "POST" },
  );
}

// ---------------------------------------------------------------------------
// Jobs (T-B-10)
// ---------------------------------------------------------------------------

/**
 * Upload un fichier de logs (T-F-07 : retry exponentiel sur erreur réseau /
 * 5xx + abort propre). Retourne le Job en `queued`.
 */
export async function uploadLogs(
  sessionId: string,
  file: File,
  onProgress?: (loaded: number, total: number) => void,
  signal?: AbortSignal,
): Promise<UploadAccepted> {
  const body = await uploadFile(
    apiUrl(`/api/v1/sessions/${sessionId}/upload`),
    file,
    "file",
    { onProgress, signal },
  );
  return body as UploadAccepted;
}

export async function getJob(jobId: string): Promise<Job> {
  return fetchJson<Job>(`/api/v1/jobs/${jobId}`);
}

/**
 * T-B-18 — Page[T] désormais.
 */
export async function listJobs(perPage = 50): Promise<Page<Job>> {
  return fetchJson<Page<Job>>(`/api/v1/jobs?per_page=${perPage}`);
}

/**
 * Polle un job toutes les `intervalMs` jusqu'à `done` ou `failed`.
 * Cap par défaut 30 min — au-delà, rejette.
 *
 * Résilience : une ingestion de gros fichier dure 15-20 min — un 500
 * transitoire (backend qui redémarre, proxy, réseau) ne doit PAS faire
 * conclure « échec » alors que le job continue côté worker. On tolère
 * jusqu'à `maxConsecutiveErrors` sondes ratées d'affilée (backoff léger),
 * le compteur repart à zéro dès qu'une sonde répond.
 */
export async function pollJob(
  jobId: string,
  opts: {
    intervalMs?: number;
    maxDurationMs?: number;
    maxConsecutiveErrors?: number;
    onUpdate?: (job: Job) => void;
    signal?: AbortSignal;
  } = {},
): Promise<Job> {
  const interval = opts.intervalMs ?? 1000;
  const maxDuration = opts.maxDurationMs ?? 30 * 60 * 1000;
  const maxErrors = opts.maxConsecutiveErrors ?? 10;
  const start = Date.now();
  let consecutiveErrors = 0;
  while (true) {
    if (opts.signal?.aborted) throw new Error("polling aborted");
    try {
      const job = await getJob(jobId);
      consecutiveErrors = 0;
      opts.onUpdate?.(job);
      if (job.state === "done" || job.state === "failed") return job;
    } catch (err) {
      consecutiveErrors += 1;
      if (consecutiveErrors >= maxErrors) throw err;
    }
    if (Date.now() - start > maxDuration) {
      throw new Error(`polling timeout after ${maxDuration}ms`);
    }
    // Backoff léger quand les sondes échouent (1 s → 5 s max).
    const wait = interval * Math.min(consecutiveErrors + 1, 5);
    await new Promise<void>((r) => setTimeout(r, wait));
  }
}

/**
 * Variante SSE (1 connexion HTTP au lieu d'un poll). Utilise
 * EventSource côté browser. Renvoie l'AbortController pour fermer.
 */
export function streamJob(
  jobId: string,
  onUpdate: (job: Job) => void,
  onTerminal?: (job: Job) => void,
): { close: () => void } {
  const es = new EventSource(apiUrl(`/api/v1/jobs/${jobId}/stream`));
  es.addEventListener("update", (ev) => {
    try {
      const job = JSON.parse((ev as MessageEvent<string>).data) as Job;
      onUpdate(job);
      if (job.state === "done" || job.state === "failed") {
        onTerminal?.(job);
        es.close();
      }
    } catch (e) {
      console.error("streamJob parse error", e);
    }
  });
  es.addEventListener("error", () => es.close());
  return { close: () => es.close() };
}

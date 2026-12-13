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

export interface ExportJob {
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

export interface ExportJobPage {
  items: ExportJob[];
  total: number;
  page: number;
  per_page: number;
  pages: number;
  has_next: boolean;
  has_prev: boolean;
}

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`${res.status} ${path}: ${await res.text()}`);
  }
  return res.json() as Promise<T>;
}

async function fetchEmpty(path: string, init?: RequestInit): Promise<void> {
  const res = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`${res.status} ${path}: ${await res.text()}`);
  }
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

export async function getExportJob(jobId: string): Promise<ExportJob> {
  return fetchJson<ExportJob>(`/api/v1/jobs/${encodeURIComponent(jobId)}`);
}

export async function retryExportJob(
  sessionId: string,
  jobId: string,
): Promise<ExportJobAccepted> {
  return fetchJson<ExportJobAccepted>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/exports/${encodeURIComponent(jobId)}/retry`,
    { method: "POST" },
  );
}

export async function deleteExportJob(
  sessionId: string,
  jobId: string,
): Promise<void> {
  return fetchEmpty(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/exports/${encodeURIComponent(jobId)}`,
    { method: "DELETE" },
  );
}

export async function listExportJobs(perPage = 50): Promise<ExportJobPage> {
  return fetchJson<ExportJobPage>(
    `/api/v1/jobs?per_page=${encodeURIComponent(String(perPage))}`,
  );
}

export async function pollExportJob(
  jobId: string,
  opts: {
    intervalMs?: number;
    maxDurationMs?: number;
    onUpdate?: (job: ExportJob) => void;
    signal?: AbortSignal;
  } = {},
): Promise<ExportJob> {
  const interval = opts.intervalMs ?? 1000;
  const maxDuration = opts.maxDurationMs ?? 30 * 60 * 1000;
  const start = Date.now();
  while (true) {
    if (opts.signal?.aborted) throw new Error("polling aborted");
    const job = await getExportJob(jobId);
    opts.onUpdate?.(job);
    if (job.state === "done" || job.state === "failed") return job;
    if (Date.now() - start > maxDuration) {
      throw new Error(`polling timeout after ${maxDuration}ms`);
    }
    await new Promise<void>((resolve) => setTimeout(resolve, interval));
  }
}

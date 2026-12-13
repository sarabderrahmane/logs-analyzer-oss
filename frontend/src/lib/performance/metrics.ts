export type PerformanceMetricKind =
  | "api_fetch"
  | "navigation"
  | "paint"
  | "lcp"
  | "long_task"
  | "route_change";

export interface PerformanceMetric {
  id: string;
  kind: PerformanceMetricKind;
  name: string;
  duration_ms: number;
  server_duration_ms?: number;
  ts: string;
  path?: string;
  status?: number;
}

const STORAGE_KEY = "logs-analyzer.performance.metrics";
const MAX_METRICS = 200;

function id(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return crypto.randomUUID();
  }
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
}

function safePath(input: RequestInfo | URL): string | undefined {
  try {
    const raw =
      typeof input === "string"
        ? input
        : input instanceof URL
          ? input.toString()
          : input.url;
    const url = new URL(raw, window.location.origin);
    return url.pathname;
  } catch {
    return undefined;
  }
}

function serverDuration(response: Response): number | undefined {
  const processTime = Number(response.headers.get("x-process-time-ms"));
  if (Number.isFinite(processTime) && processTime >= 0) {
    return Math.round(processTime);
  }
  const timing = response.headers.get("server-timing") ?? "";
  const match = timing.match(/(?:^|,\s*)app;dur=([0-9.]+)/);
  if (!match) return undefined;
  const value = Number(match[1]);
  return Number.isFinite(value) && value >= 0 ? Math.round(value) : undefined;
}

export function readPerformanceMetrics(): PerformanceMetric[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as PerformanceMetric[]) : [];
  } catch {
    return [];
  }
}

export function clearPerformanceMetrics(): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.removeItem(STORAGE_KEY);
    window.dispatchEvent(new CustomEvent("logs-analyzer:performance-updated"));
  } catch {
    // ignore
  }
}

export function recordPerformanceMetric(
  metric: Omit<PerformanceMetric, "id" | "ts">,
): void {
  if (typeof window === "undefined") return;
  try {
    const next: PerformanceMetric = {
      ...metric,
      id: id(),
      ts: new Date().toISOString(),
    };
    const metrics = [...readPerformanceMetrics(), next].slice(-MAX_METRICS);
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(metrics));
    window.dispatchEvent(new CustomEvent("logs-analyzer:performance-updated"));
  } catch {
    // ignore
  }
}

let fetchInstalled = false;
let observersInstalled = false;

export function installFetchProfiler(): void {
  if (typeof window === "undefined" || fetchInstalled) return;
  fetchInstalled = true;
  const original = window.fetch.bind(window);
  window.fetch = async (input, init) => {
    const path = safePath(input);
    const shouldMeasure = Boolean(path?.startsWith("/api/"));
    const start = shouldMeasure ? performance.now() : 0;
    try {
      const response = await original(input, init);
      if (shouldMeasure) {
        recordPerformanceMetric({
          kind: "api_fetch",
          name: path ?? "api",
          path,
          status: response.status,
          duration_ms: Math.round(performance.now() - start),
          server_duration_ms: serverDuration(response),
        });
      }
      return response;
    } catch (error) {
      if (shouldMeasure) {
        recordPerformanceMetric({
          kind: "api_fetch",
          name: path ?? "api",
          path,
          duration_ms: Math.round(performance.now() - start),
        });
      }
      throw error;
    }
  };
}

export function installBrowserPerformanceObservers(): void {
  if (typeof window === "undefined" || observersInstalled) return;
  observersInstalled = true;

  window.setTimeout(() => {
    const nav = performance.getEntriesByType("navigation")[0] as
      | PerformanceNavigationTiming
      | undefined;
    if (nav) {
      recordPerformanceMetric({
        kind: "navigation",
        name: "document",
        path: window.location.pathname,
        duration_ms: Math.round(nav.loadEventEnd || nav.duration),
      });
    }
    for (const entry of performance.getEntriesByType("paint")) {
      recordPerformanceMetric({
        kind: "paint",
        name: entry.name,
        path: window.location.pathname,
        duration_ms: Math.round(entry.startTime),
      });
    }
  }, 0);

  if ("PerformanceObserver" in window) {
    try {
      const lcp = new PerformanceObserver((list) => {
        const last = list.getEntries().at(-1);
        if (!last) return;
        recordPerformanceMetric({
          kind: "lcp",
          name: "largest-contentful-paint",
          path: window.location.pathname,
          duration_ms: Math.round(last.startTime),
        });
      });
      lcp.observe({ type: "largest-contentful-paint", buffered: true });
    } catch {
      // unsupported browser
    }

    try {
      const longTasks = new PerformanceObserver((list) => {
        for (const entry of list.getEntries()) {
          recordPerformanceMetric({
            kind: "long_task",
            name: "main-thread",
            path: window.location.pathname,
            duration_ms: Math.round(entry.duration),
          });
        }
      });
      longTasks.observe({ type: "longtask", buffered: true });
    } catch {
      // unsupported browser
    }
  }
}

export function recordRouteChange(path: string): void {
  recordPerformanceMetric({
    kind: "route_change",
    name: "route",
    path,
    duration_ms: 0,
  });
}

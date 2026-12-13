import type { PerformanceMetric } from "./metrics";

export type PerformanceSeverity = "critical" | "warning" | "ok";

export interface EndpointPerformance {
  path: string;
  count: number;
  avg_ms: number;
  avg_server_ms: number | undefined;
  p50_ms: number;
  p95_ms: number;
  max_ms: number;
  error_count: number;
}

export interface PerformanceRecommendation {
  id: string;
  severity: PerformanceSeverity;
  title: string;
  detail: string;
  action: string;
}

export interface PerformanceSummary {
  total: number;
  apiCount: number;
  apiP50: number;
  apiP95: number;
  slowApi: PerformanceMetric[];
  longTasks: PerformanceMetric[];
  lcp: PerformanceMetric | undefined;
  endpoints: EndpointPerformance[];
  recommendations: PerformanceRecommendation[];
}

function percentile(values: number[], pct: number): number {
  if (values.length === 0) return 0;
  const sorted = [...values].sort((a, b) => a - b);
  const rank = Math.ceil((pct / 100) * sorted.length) - 1;
  const index = Math.max(0, Math.min(sorted.length - 1, rank));
  return sorted[index] ?? 0;
}

function avg(values: number[]): number {
  if (values.length === 0) return 0;
  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

function endpointStats(api: PerformanceMetric[]): EndpointPerformance[] {
  const byPath = new Map<string, PerformanceMetric[]>();
  for (const metric of api) {
    const path = metric.path ?? metric.name;
    byPath.set(path, [...(byPath.get(path) ?? []), metric]);
  }
  return [...byPath.entries()]
    .map(([path, items]) => {
      const durations = items.map((item) => item.duration_ms);
      const serverDurations = items
        .map((item) => item.server_duration_ms)
        .filter((value): value is number => typeof value === "number");
      return {
        path,
        count: items.length,
        avg_ms: Math.round(avg(durations)),
        avg_server_ms:
          serverDurations.length > 0 ? Math.round(avg(serverDurations)) : undefined,
        p50_ms: percentile(durations, 50),
        p95_ms: percentile(durations, 95),
        max_ms: Math.max(...durations),
        error_count: items.filter((item) => (item.status ?? 0) >= 500).length,
      };
    })
    .sort(
      (a, b) =>
        b.p95_ms - a.p95_ms ||
        b.max_ms - a.max_ms ||
        b.error_count - a.error_count,
    );
}

function recommendationSeverity(value: number, warn: number, critical: number) {
  if (value >= critical) return "critical";
  if (value >= warn) return "warning";
  return "ok";
}

function buildRecommendations(args: {
  apiP95: number;
  endpoints: EndpointPerformance[];
  longTasks: PerformanceMetric[];
  lcp: PerformanceMetric | undefined;
}): PerformanceRecommendation[] {
  const recommendations: PerformanceRecommendation[] = [];

  const apiSeverity = recommendationSeverity(args.apiP95, 800, 2_000);
  if (apiSeverity !== "ok") {
    const slowest = args.endpoints[0];
    const serverHint =
      slowest?.avg_server_ms && slowest.avg_server_ms >= 500
        ? ` Temps serveur moyen observe: ${slowest.avg_server_ms} ms.`
        : "";
    recommendations.push({
      id: "api-p95",
      severity: apiSeverity,
      title: "API p95 trop eleve",
      detail: `p95 API observe a ${Math.round(args.apiP95)} ms${
        slowest ? `, endpoint le plus lent: ${slowest.path}` : ""
      }.${serverHint}`,
      action: slowest?.avg_server_ms && slowest.avg_server_ms >= 500
        ? "Profiler la requete backend, ajouter cache serveur ou pagination plus stricte."
        : "Reduire le payload et verifier le rendu client autour de cet appel.",
    });
  }

  const failing = args.endpoints.find((endpoint) => endpoint.error_count > 0);
  if (failing) {
    recommendations.push({
      id: "api-errors",
      severity: "critical",
      title: "Erreurs serveur detectees",
      detail: `${failing.error_count} erreur(s) 5xx sur ${failing.path}.`,
      action: "Verifier les logs backend et ajouter un test de non-regression.",
    });
  }

  if (args.lcp) {
    const lcpSeverity = recommendationSeverity(args.lcp.duration_ms, 2_500, 4_000);
    if (lcpSeverity !== "ok") {
      recommendations.push({
        id: "lcp",
        severity: lcpSeverity,
        title: "LCP degrade",
        detail: `Dernier LCP a ${args.lcp.duration_ms} ms sur ${
          args.lcp.path ?? "la page courante"
        }.`,
        action:
          "Reduire le rendu initial: lazy mount des graphes, donnees critiques en premier.",
      });
    }
  }

  const worstLongTask = args.longTasks[0];
  if (worstLongTask && worstLongTask.duration_ms >= 100) {
    recommendations.push({
      id: "long-task",
      severity: worstLongTask.duration_ms >= 250 ? "critical" : "warning",
      title: "Main thread bloque",
      detail: `Long task max a ${worstLongTask.duration_ms} ms sur ${
        worstLongTask.path ?? "la page courante"
      }.`,
      action:
        "Decouper le calcul client, virtualiser les listes ou reporter les graphes lourds.",
    });
  }

  return recommendations.slice(0, 5);
}

export function buildPerformanceSummary(
  metrics: PerformanceMetric[],
): PerformanceSummary {
  const api = metrics.filter((m) => m.kind === "api_fetch");
  const apiDurations = api.map((m) => m.duration_ms);
  const slowApi = [...api]
    .sort((a, b) => b.duration_ms - a.duration_ms)
    .slice(0, 8);
  const longTasks = metrics
    .filter((m) => m.kind === "long_task")
    .sort((a, b) => b.duration_ms - a.duration_ms)
    .slice(0, 5);
  const lcp = metrics.filter((m) => m.kind === "lcp").at(-1);
  const endpoints = endpointStats(api).slice(0, 8);
  const apiP95 = percentile(apiDurations, 95);

  return {
    total: metrics.length,
    apiCount: api.length,
    apiP50: percentile(apiDurations, 50),
    apiP95,
    slowApi,
    longTasks,
    lcp,
    endpoints,
    recommendations: buildRecommendations({
      apiP95,
      endpoints,
      longTasks,
      lcp,
    }),
  };
}

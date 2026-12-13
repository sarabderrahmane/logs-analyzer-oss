import { describe, expect, it } from "vitest";

import { buildPerformanceSummary } from "./analysis";
import type { PerformanceMetric } from "./metrics";

function metric(
  partial: Omit<PerformanceMetric, "id" | "ts">,
  index = 0,
): PerformanceMetric {
  return {
    id: `m-${index}`,
    ts: `2026-01-01T00:00:0${index}.000Z`,
    ...partial,
  };
}

describe("performance analysis", () => {
  it("aggregates API endpoints by path and computes percentiles", () => {
    const summary = buildPerformanceSummary([
      metric({
        kind: "api_fetch",
        name: "/api/a",
        path: "/api/a",
        duration_ms: 100,
        server_duration_ms: 40,
      }, 1),
      metric({
        kind: "api_fetch",
        name: "/api/a",
        path: "/api/a",
        duration_ms: 300,
        server_duration_ms: 80,
      }, 2),
      metric({ kind: "api_fetch", name: "/api/b", path: "/api/b", duration_ms: 1_200 }, 3),
    ]);

    expect(summary.apiCount).toBe(3);
    expect(summary.apiP50).toBe(300);
    expect(summary.apiP95).toBe(1_200);
    expect(summary.endpoints[0]).toMatchObject({
      path: "/api/b",
      count: 1,
      p95_ms: 1_200,
      max_ms: 1_200,
    });
    expect(summary.endpoints[1]).toMatchObject({
      path: "/api/a",
      count: 2,
      avg_server_ms: 60,
      p50_ms: 100,
      p95_ms: 300,
    });
  });

  it("raises recommendations for slow API, 5xx, LCP and long tasks", () => {
    const summary = buildPerformanceSummary([
      metric({
        kind: "api_fetch",
        name: "/api/v1/sessions",
        path: "/api/v1/sessions",
        status: 200,
        duration_ms: 2_400,
      }, 1),
      metric({
        kind: "api_fetch",
        name: "/api/v1/stats",
        path: "/api/v1/stats",
        status: 502,
        duration_ms: 250,
      }, 2),
      metric({
        kind: "lcp",
        name: "largest-contentful-paint",
        path: "/sessions/1",
        duration_ms: 4_100,
      }, 3),
      metric({
        kind: "long_task",
        name: "main-thread",
        path: "/sessions/1",
        duration_ms: 275,
      }, 4),
    ]);

    expect(summary.recommendations.map((item) => item.id)).toEqual([
      "api-p95",
      "api-errors",
      "lcp",
      "long-task",
    ]);
    expect(summary.recommendations[0]).toMatchObject({
      severity: "critical",
      title: "API p95 trop eleve",
    });
    expect(summary.recommendations[2]).toMatchObject({
      severity: "critical",
      title: "LCP degrade",
    });
  });

  it("returns no recommendation when local metrics are healthy", () => {
    const summary = buildPerformanceSummary([
      metric({
        kind: "api_fetch",
        name: "/api/v1/sessions",
        path: "/api/v1/sessions",
        status: 200,
        duration_ms: 120,
      }, 1),
      metric({
        kind: "lcp",
        name: "largest-contentful-paint",
        path: "/sessions",
        duration_ms: 1_200,
      }, 2),
    ]);

    expect(summary.recommendations).toEqual([]);
  });
});

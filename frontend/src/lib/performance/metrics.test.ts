import { beforeEach, describe, expect, it, vi } from "vitest";

async function freshMetricsModule() {
  vi.resetModules();
  return await import("./metrics");
}

describe("performance metrics", () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.restoreAllMocks();
    Object.defineProperty(window, "fetch", {
      configurable: true,
      writable: true,
      value: vi.fn(),
    });
  });

  it("stores metrics and keeps only the latest 200 entries", async () => {
    const { readPerformanceMetrics, recordPerformanceMetric } =
      await freshMetricsModule();

    for (let i = 0; i < 205; i += 1) {
      recordPerformanceMetric({
        kind: "api_fetch",
        name: `request-${i}`,
        duration_ms: i,
        path: `/api/${i}`,
        status: 200,
      });
    }

    const metrics = readPerformanceMetrics();
    expect(metrics).toHaveLength(200);
    expect(metrics[0]?.name).toBe("request-5");
    expect(metrics.at(-1)?.name).toBe("request-204");
  });

  it("clears stored metrics and notifies listeners", async () => {
    const {
      clearPerformanceMetrics,
      readPerformanceMetrics,
      recordPerformanceMetric,
    } = await freshMetricsModule();
    const listener = vi.fn();
    window.addEventListener("logs-analyzer:performance-updated", listener);

    recordPerformanceMetric({
      kind: "lcp",
      name: "largest-contentful-paint",
      duration_ms: 1_250,
    });
    clearPerformanceMetrics();

    expect(readPerformanceMetrics()).toEqual([]);
    expect(listener).toHaveBeenCalledTimes(2);
    window.removeEventListener("logs-analyzer:performance-updated", listener);
  });

  it("profiles API fetches without recording non-API requests", async () => {
    const { installFetchProfiler, readPerformanceMetrics } =
      await freshMetricsModule();
    const fetchMock = vi.fn().mockResolvedValue(
      new Response("", {
        status: 202,
        headers: { "X-Process-Time-Ms": "12.4" },
      }),
    );
    Object.defineProperty(window, "fetch", {
      configurable: true,
      writable: true,
      value: fetchMock,
    });
    vi.spyOn(window.performance, "now")
      .mockReturnValueOnce(10)
      .mockReturnValueOnce(55);

    installFetchProfiler();

    await window.fetch("/api/v1/sessions");
    await window.fetch("/assets/logo.svg");

    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(readPerformanceMetrics()).toMatchObject([
      {
        kind: "api_fetch",
        name: "/api/v1/sessions",
        path: "/api/v1/sessions",
        status: 202,
        duration_ms: 45,
        server_duration_ms: 12,
      },
    ]);
  });
});

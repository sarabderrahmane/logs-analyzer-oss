import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AggregationsPanel } from "./AggregationsPanel";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

const SUMMARY_PAYLOAD = {
  total_hits: 12345,
  unique_urls: 678,
  unique_ips: 42,
  googlebot_hits: 9000,
  avg_response_ms: 240,
  p50_response_ms: 180,
  p95_response_ms: 800,
  status: {
    http_2xx: 12090,
    http_3xx: 200,
    http_4xx: 50,
    http_5xx: 5,
    other: 0,
  },
  top_templates: [
    { template: "PDP", urls: 200, hits: 5000, avg_ttfb_ms: 250 },
    { template: "PLP", urls: 50, hits: 2000, avg_ttfb_ms: 400 },
    { template: "BLOG", urls: 100, hits: 1000, avg_ttfb_ms: 300 },
  ],
};

function mockFetchByPath() {
  globalThis.fetch = vi.fn(async (input) => {
    const url = typeof input === "string" ? input : (input as Request).url;
    if (url.includes("/segment-summary")) {
      return new Response(JSON.stringify(SUMMARY_PAYLOAD), { status: 200 });
    }
    return new Response("{}", { status: 200 });
  }) as unknown as typeof fetch;
}

describe("AggregationsPanel (T-F-29)", () => {
  const originalFetch = globalThis.fetch;
  beforeEach(() => {
    mockFetchByPath();
  });
  afterEach(() => {
    globalThis.fetch = originalFetch;
    vi.clearAllMocks();
  });

  it("renders KPIs (total hits, URLs uniques, Googlebot, p50, p95)", async () => {
    render(<AggregationsPanel sessionId="s1" params={{}} />, {
      wrapper: wrapper(),
    });
    await waitFor(() => {
      expect(screen.getByTestId("aggregations-kpis")).toBeInTheDocument();
    });
    // total_hits 12 345 (fr-FR formatting → "12 345" with NBSP)
    expect(screen.getByText(/12.*345/)).toBeInTheDocument();
    expect(screen.getByText(/678/)).toBeInTheDocument();
    expect(screen.getByText(/p50/i)).toBeInTheDocument();
    expect(screen.getByText(/p95/i)).toBeInTheDocument();
    // p50 ms shown
    expect(screen.getByText("180 ms")).toBeInTheDocument();
    expect(screen.getByText("800 ms")).toBeInTheDocument();
  });

  it("renders status code distribution mini-bar", async () => {
    render(<AggregationsPanel sessionId="s1" params={{}} />, {
      wrapper: wrapper(),
    });
    await waitFor(() => {
      expect(
        screen.getByRole("img", { name: /Distribution des status codes/i }),
      ).toBeInTheDocument();
    });
    // 200 redirects, 50 4xx, 5 5xx, 12090 2xx (12345 - 255)
    expect(screen.getByText("200")).toBeInTheDocument();
    expect(screen.getByText("50")).toBeInTheDocument();
    expect(screen.getByText("5")).toBeInTheDocument();
  });

  it("renders top 5 templates sorted by hits desc", async () => {
    render(<AggregationsPanel sessionId="s1" params={{}} />, {
      wrapper: wrapper(),
    });
    await waitFor(() => {
      expect(
        screen.getByTestId("aggregations-top-templates"),
      ).toBeInTheDocument();
    });
    const items = screen.getAllByRole("listitem");
    expect(items.length).toBeGreaterThanOrEqual(3);
    expect(items[0].textContent).toContain("PDP");
    expect(items[1].textContent).toContain("PLP");
    expect(items[2].textContent).toContain("BLOG");
  });

  it("passes current segment params to the preview endpoint", async () => {
    render(
      <AggregationsPanel
        sessionId="s1"
        params={{ bot_family: "googlebot", status_min: 500, template_glob: "%PDP%" }}
      />,
      { wrapper: wrapper() },
    );
    await waitFor(() => {
      expect(screen.getByTestId("aggregations-kpis")).toBeInTheDocument();
    });
    const calls = (globalThis.fetch as unknown as ReturnType<typeof vi.fn>).mock
      .calls;
    const [url] = calls.find(([input]) => String(input).includes("/segment-summary")) ?? [];
    expect(String(url)).toContain("bot_family=googlebot");
    expect(String(url)).toContain("status_min=500");
    expect(String(url)).toContain("template_glob=%25PDP%25");
  });

  it("shows skeleton while loading", () => {
    // Make fetch hang
    globalThis.fetch = vi.fn(() => new Promise(() => {})) as unknown as typeof fetch;
    render(<AggregationsPanel sessionId="s2" params={{}} />, {
      wrapper: wrapper(),
    });
    expect(screen.getByTestId("aggregations-loading")).toBeInTheDocument();
  });
});

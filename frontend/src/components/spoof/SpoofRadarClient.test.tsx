/**
 * T-F-47 / Phase 3.1 — Tests SpoofRadarClient.
 *
 * Le composant consomme le payload backend réel
 * ({ suspects, total_suspect_hits }) + /stats pour le ratio trafic.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SpoofRadarClient } from "./SpoofRadarClient";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

function json(body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });
}

/** Mock fetch discriminé par URL : spoof-radar vs /stats. */
function mockFetch(radar: unknown, stats: unknown = { total_hits: 0 }) {
  globalThis.fetch = vi.fn().mockImplementation((input: RequestInfo | URL) => {
    const url = String(input);
    if (url.includes("spoof-radar")) {
      if (radar === null) {
        return Promise.resolve(new Response("nf", { status: 404 }));
      }
      return Promise.resolve(json(radar));
    }
    return Promise.resolve(json(stats));
  });
}

describe("SpoofRadarClient", () => {
  const originalFetch = globalThis.fetch;
  beforeEach(() => {
    vi.restoreAllMocks();
  });
  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("renders fallback when endpoint unavailable", async () => {
    mockFetch(null);
    render(<SpoofRadarClient sessionId="s1" />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(
        screen.getByText(/n'a pas répondu/),
      ).toBeInTheDocument();
    });
  });

  it("renders empty state when no suspects", async () => {
    mockFetch({ suspects: [], total_suspect_hits: 0 });
    render(<SpoofRadarClient sessionId="s1" />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(
        screen.getByText(/Aucune IP suspecte détectée/),
      ).toBeInTheDocument();
    });
  });

  it("shows alert banner when spoof ratio > 1%", async () => {
    mockFetch(
      {
        suspects: [
          {
            client_ip: "1.2.3.4",
            family: "googlebot",
            hits: 200,
            score: 60,
            reasons: ["ip_outside_official_range"],
            inconclusive_hits: 0,
          },
        ],
        total_suspect_hits: 200,
      },
      { total_hits: 1000 },
    );
    render(<SpoofRadarClient sessionId="s1" />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(screen.getByRole("alert")).toBeInTheDocument();
    });
    expect(screen.getAllByText(/20\.00%/).length).toBeGreaterThan(0);
  });

  it("renders KPIs, uncertainty and IP table when data present", async () => {
    mockFetch(
      {
        suspects: [
          {
            client_ip: "1.2.3.4",
            family: "googlebot",
            hits: 50,
            score: 90,
            reasons: ["ip_outside_official_range", "polymorphic_user_agent"],
            inconclusive_hits: 12,
          },
          {
            client_ip: "5.6.7.8",
            family: "gptbot",
            hits: 10,
            score: 30,
            reasons: ["polymorphic_user_agent"],
            inconclusive_hits: 3,
          },
        ],
        total_suspect_hits: 60,
      },
      { total_hits: 100000 },
    );
    render(<SpoofRadarClient sessionId="s1" />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(screen.getByText(/Top IPs suspectes/)).toBeInTheDocument();
    });
    expect(screen.getAllByText(/IPs suspectes/).length).toBeGreaterThan(0);
    expect(screen.getByText(/Hits suspects/)).toBeInTheDocument();
    // Phase 3.1 — le KPI d'incertitude est affiché (12 + 3 = 15).
    expect(screen.getByText(/Hits indéterminés/)).toBeInTheDocument();
    expect(screen.getByText("15")).toBeInTheDocument();
    // No alert because ratio = 60/100000 = 0.06% < 1%
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});

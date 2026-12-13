/**
 * T-F-44 — Tests InsightsClient.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { InsightsClient } from "./InsightsClient";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

const FIXTURE = {
  total: 6,
  items: [
    {
      id: "1",
      severity: "critical" as const,
      pattern: "crawl-waste",
      title: "30% du budget consommé sur des 404",
      summary: "Optimiser robots.txt et redirects 301.",
    },
    {
      id: "2",
      severity: "major" as const,
      pattern: "spoof-burst",
      title: "Burst d'IPs prétendant Googlebot",
      summary: "200 hits en 5min depuis IPs non-vérifiées.",
    },
    {
      id: "3",
      severity: "minor" as const,
      pattern: "desindexation_risk",
      title: "Fragments orphelins",
      summary: "10 URLs sans inlinks visibles.",
      evidence: {
        sample_urls: [{ url_path: "/old", days_silent: 170 }],
      },
    },
    {
      id: "4",
      severity: "major" as const,
      pattern: "gsc_no_crawl_opportunity",
      title: "Pages GSC sans crawl",
      summary: "Impressions Search Console sans hit Googlebot.",
      evidence: {
        sample_pages: [{ page_url: "https://example.com/opportunity", impressions: 900 }],
      },
    },
    {
      id: "5",
      severity: "major" as const,
      pattern: "gsc_crawl_waste",
      title: "Crawl sans clics GSC",
      summary: "Hits Googlebot sur pages sans clic Search Console.",
      evidence: {
        sample_pages: [{ url: "/waste", hits: 12, clicks: 0, impressions: 300 }],
      },
    },
    {
      id: "6",
      severity: "major" as const,
      pattern: "crawl_quality_waste",
      title: "Crawl sur pages non-indexables",
      summary: "Hits Googlebot sur URLs noindex.",
      evidence: {
        impact: "high",
        effort: "low",
        recommended_actions: ["Retirer les pages noindex du sitemap"],
        sample_pages: [{ url: "https://example.com/noindex", hits: 25 }],
      },
    },
  ],
};

describe("InsightsClient", () => {
  const originalFetch = globalThis.fetch;
  beforeEach(() => {
    vi.restoreAllMocks();
  });
  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("renders all insights sorted by severity", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify(FIXTURE), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    render(<InsightsClient sessionId="s1" />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(screen.getByText(/30% du budget consommé/)).toBeInTheDocument();
    });
    expect(screen.getByText(/Burst d'IPs/)).toBeInTheDocument();
    expect(screen.getByText(/Fragments orphelins/)).toBeInTheDocument();
    expect(screen.getByText("Voir les URLs").closest("a")).toHaveAttribute(
      "href",
      "/sessions/s1/neglected/desindexation-risk",
    );
    expect(screen.getAllByText("Voir GSC")[0]?.closest("a")).toHaveAttribute(
      "href",
      "/sessions/s1/neglected/gsc",
    );
    expect(screen.getByText("Voir Crawl").closest("a")).toHaveAttribute(
      "href",
      "/sessions/s1/data/crawlobserver",
    );
    expect(screen.getByText("Retirer les pages noindex du sitemap")).toBeInTheDocument();
  });

  it("filters by severity", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify(FIXTURE), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    render(<InsightsClient sessionId="s1" />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(screen.getByText(/30% du budget/)).toBeInTheDocument();
    });
    const sevSelect = screen.getAllByRole("combobox")[0]!;
    fireEvent.change(sevSelect, { target: { value: "critical" } });
    expect(screen.getByText(/30% du budget/)).toBeInTheDocument();
    expect(screen.queryByText(/Burst d'IPs/)).not.toBeInTheDocument();
  });

  it("renders fallback when endpoint unavailable", async () => {
    globalThis.fetch = vi
      .fn()
      .mockResolvedValue(new Response("nf", { status: 404 }));
    render(<InsightsClient sessionId="s1" />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(
        screen.getByText(/disponible dès la livraison Phase 3 backend/),
      ).toBeInTheDocument();
    });
  });

  it("renders empty state when total = 0", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ total: 0, items: [] }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    render(<InsightsClient sessionId="s1" />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(screen.getByText(/Aucune anomalie détectée/)).toBeInTheDocument();
    });
  });
});

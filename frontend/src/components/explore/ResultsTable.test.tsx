import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ResultsTable } from "./ResultsTable";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

const PAGE_1 = {
  items: [
    { url_path: "/a", hits: 100, days_crawled: 5, template: "PDP" },
    { url_path: "/b", hits: 80, days_crawled: 3, template: "PLP" },
  ],
  total: 4,
  page: 1,
  per_page: 2,
  pages: 2,
  has_next: true,
  has_prev: false,
};

const PAGE_2 = {
  items: [
    { url_path: "/c", hits: 60, days_crawled: 2, template: "PDP" },
    { url_path: "/d", hits: 40, days_crawled: 1, template: "BLOG" },
  ],
  total: 4,
  page: 2,
  per_page: 2,
  pages: 2,
  has_next: false,
  has_prev: true,
};

describe("ResultsTable (T-F-32)", () => {
  const originalFetch = globalThis.fetch;
  beforeEach(() => {
    let calls = 0;
    globalThis.fetch = vi.fn(async (input) => {
      const url = typeof input === "string" ? input : (input as Request).url;
      if (url.includes("/top-urls")) {
        calls += 1;
        return new Response(JSON.stringify(calls === 1 ? PAGE_1 : PAGE_2), {
          status: 200,
        });
      }
      return new Response("{}", { status: 200 });
    }) as unknown as typeof fetch;
  });
  afterEach(() => {
    globalThis.fetch = originalFetch;
    vi.clearAllMocks();
  });

  it("renders the first page items and a sentinel", async () => {
    render(<ResultsTable sessionId="s1" params={{}} />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(screen.getByText("/a")).toBeInTheDocument();
      expect(screen.getByText("/b")).toBeInTheDocument();
    });
    expect(screen.getByTestId("results-sentinel")).toBeInTheDocument();
  });

  it("shows total count and lines loaded", async () => {
    render(<ResultsTable sessionId="s1" params={{}} />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(screen.getByText(/lignes chargées/i)).toBeInTheDocument();
    });
    // "2 / 4 lignes chargées"
    expect(screen.getByText(/2 \/ 4/)).toBeInTheDocument();
  });

  it("does not render 'Fin des résultats' while has_next is true", async () => {
    render(<ResultsTable sessionId="s1" params={{}} />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(screen.getByText("/a")).toBeInTheDocument();
    });
    expect(screen.queryByText(/Fin des résultats/i)).not.toBeInTheDocument();
  });
});

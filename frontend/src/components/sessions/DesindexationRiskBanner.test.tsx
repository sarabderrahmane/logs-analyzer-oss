/**
 * EXT-A — Tests DesindexationRiskBanner.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DesindexationRiskBanner } from "./DesindexationRiskBanner";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

describe("DesindexationRiskBanner", () => {
  const originalFetch = globalThis.fetch;
  beforeEach(() => {
    vi.restoreAllMocks();
  });
  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("does not render when total = 0", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ total: 0, items: [] }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    const { container } = render(<DesindexationRiskBanner sessionId="s1" />, {
      wrapper: wrapper(),
    });
    await waitFor(() => {
      expect(container.firstChild).toBeNull();
    });
  });

  it("renders alert with count when total > 0", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          total: 42,
          items: [
            { url: "/old", last_seen_googlebot: "2025-12-01", days_since: 150 },
          ],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
    render(<DesindexationRiskBanner sessionId="s1" />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(screen.getByRole("alert")).toBeInTheDocument();
    });
    expect(screen.getByText(/42 pages? en zone de désindexation/)).toBeInTheDocument();
  });

  it("renders nothing when endpoint is unavailable (404)", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response("Not Found", { status: 404 }),
    );
    const { container } = render(<DesindexationRiskBanner sessionId="s1" />, {
      wrapper: wrapper(),
    });
    await waitFor(() => {
      expect(container.firstChild).toBeNull();
    });
  });
});

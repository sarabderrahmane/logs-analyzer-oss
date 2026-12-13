/**
 * EXT-C — Tests ActiveInactiveCard.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ActiveInactiveCard } from "./ActiveInactiveCard";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

describe("ActiveInactiveCard", () => {
  const originalFetch = globalThis.fetch;
  beforeEach(() => {
    vi.restoreAllMocks();
  });
  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("renders ratio when both endpoints respond", async () => {
    globalThis.fetch = vi.fn().mockImplementation((url: string) => {
      const status = url.includes("active") && !url.includes("inactive") ? "active" : "inactive";
      return Promise.resolve(
        new Response(
          JSON.stringify({ count: status === "active" ? 1200 : 800 }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );
    });
    render(<ActiveInactiveCard sessionId="s1" />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(screen.getByText(/Actives/)).toBeInTheDocument();
    });
    expect(screen.getByText("1 200")).toBeInTheDocument();
    expect(screen.getByText("800")).toBeInTheDocument();
  });

  it("renders fallback when endpoint unavailable", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response("Not Found", { status: 404 }),
    );
    render(<ActiveInactiveCard sessionId="s1" />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(screen.getByText(/Disponible dès la livraison Phase 3/)).toBeInTheDocument();
    });
  });
});

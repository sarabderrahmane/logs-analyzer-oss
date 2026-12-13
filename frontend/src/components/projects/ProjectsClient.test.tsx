/**
 * T-F-52 — Tests ProjectsClient.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ProjectsClient } from "./ProjectsClient";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

describe("ProjectsClient", () => {
  const originalFetch = globalThis.fetch;
  beforeEach(() => {
    vi.restoreAllMocks();
  });
  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("renders fallback when endpoint unavailable", async () => {
    globalThis.fetch = vi
      .fn()
      .mockResolvedValue(new Response("nf", { status: 404 }));
    render(<ProjectsClient />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(
        screen.getByText(/Multi-tenant pas encore livré/),
      ).toBeInTheDocument();
    });
  });

  it("renders project cards", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          items: [
            {
              id: "p1",
              slug: "acme",
              name: "Acme Corp",
              domain: "acme.com",
              sessions_count: 5,
              alerts_count: 2,
            },
          ],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
    render(<ProjectsClient />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(screen.getByText(/Acme Corp/)).toBeInTheDocument();
    });
    expect(screen.getByText(/acme\.com/)).toBeInTheDocument();
  });

  it("renders empty state with create CTA", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ items: [] }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    render(<ProjectsClient />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(screen.getByText(/Aucun projet/)).toBeInTheDocument();
    });
    expect(screen.getByText(/Créer un projet/)).toBeInTheDocument();
  });
});

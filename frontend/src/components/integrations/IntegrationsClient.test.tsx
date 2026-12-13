/**
 * T-F-51 — Tests IntegrationsClient.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { IntegrationsClient } from "./IntegrationsClient";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

describe("IntegrationsClient", () => {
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
    render(<IntegrationsClient />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(
        screen.getByText(/Module Integrations pas encore livré/),
      ).toBeInTheDocument();
    });
  });

  it("renders integration cards", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          items: [
            {
              id: "i1",
              type: "slack",
              label: "SEO alerts",
              status: "connected",
              config_preview: { channel: "#seo-alerts", webhook_url: "***" },
              last_test_at: null,
              last_test_ok: null,
            },
          ],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
    render(<IntegrationsClient />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(screen.getByText(/SEO alerts/)).toBeInTheDocument();
    });
    expect(screen.getByText(/Connecté/)).toBeInTheDocument();
  });

  it("renders empty state when items=[]", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ items: [] }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    render(<IntegrationsClient />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(
        screen.getByText(/Aucune intégration/),
      ).toBeInTheDocument();
    });
  });
});

/**
 * T-F-52 — Tests ApiKeyTable.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiKeyTable } from "./ApiKeyTable";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

describe("ApiKeyTable", () => {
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
    render(<ApiKeyTable />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(
        screen.getByText(/Module API keys pas encore livré/),
      ).toBeInTheDocument();
    });
  });

  it("renders table when keys exist", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          items: [
            {
              id: "k1",
              name: "audit-seo-prod",
              prefix: "la_abc12",
              scopes: ["read:sessions", "write:sessions"],
              created_at: "2026-04-30T10:00:00Z",
              last_used_at: null,
            },
          ],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
    render(<ApiKeyTable />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(screen.getByText("audit-seo-prod")).toBeInTheDocument();
    });
    expect(screen.getByText(/la_abc12…/)).toBeInTheDocument();
  });
});

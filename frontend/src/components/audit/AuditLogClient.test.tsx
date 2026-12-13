/**
 * T-F-54 — Tests AuditLogClient.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AuditLogClient } from "./AuditLogClient";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

describe("AuditLogClient", () => {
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
    render(<AuditLogClient sessionId="s1" />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(
        screen.getByText(/Phase 4 backend en cours/),
      ).toBeInTheDocument();
    });
  });

  it("renders entries", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          total: 1,
          page: 1,
          per_page: 50,
          items: [
            {
              id: "evt1",
              timestamp: "2026-04-30T10:11:12Z",
              actor: "alice",
              action: "session.update",
              target_type: "session",
              target_id: "abc12345",
              detail: { field: "label", old: "x", new: "y" },
            },
          ],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
    render(<AuditLogClient sessionId="s1" />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(screen.getByText("session.update")).toBeInTheDocument();
    });
    expect(screen.getByText("alice")).toBeInTheDocument();
  });

  it("renders empty state when total = 0", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({ total: 0, page: 1, per_page: 50, items: [] }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
    render(<AuditLogClient sessionId="s1" />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(
        screen.getByText(/Aucun événement d'audit/),
      ).toBeInTheDocument();
    });
  });
});

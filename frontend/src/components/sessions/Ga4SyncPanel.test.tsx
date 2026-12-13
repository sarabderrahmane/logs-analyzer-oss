/**
 * Phase 6.5 — Tests Ga4SyncPanel (connecteur GA4).
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { Ga4SyncPanel } from "./Ga4SyncPanel";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

describe("Ga4SyncPanel", () => {
  const originalFetch = globalThis.fetch;
  beforeEach(() => vi.restoreAllMocks());
  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("charge le catalogue GA4 et synchronise", async () => {
    const calls: { url: string; body?: unknown }[] = [];
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/metrics/ga4/metrics")) {
        return new Response(
          JSON.stringify({ sessions: "ga4_sessions", conversions: "ga4_conversions" }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      if (init?.method === "POST" && url.endsWith("/metrics/ga4-sync")) {
        calls.push({ url, body: JSON.parse(String(init.body)) });
        return new Response(
          JSON.stringify({
            metrics: [{ metric: "ga4_sessions", kind: "number", urls: 42 }],
            rows_imported: 42,
            rows_skipped: 0,
          }),
          { status: 201, headers: { "Content-Type": "application/json" } },
        );
      }
      return new Response("{}", {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }) as typeof fetch;

    render(<Ga4SyncPanel sessionId="s1" />, { wrapper: wrapper() });

    // Le catalogue alimente le select.
    await waitFor(() => {
      expect(screen.getByRole("option", { name: /ga4_sessions/ })).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("ID de la propriété GA4"), {
      target: { value: "123456" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Synchroniser" }));

    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent(/42 URLs synchronisées/);
    });
    expect(calls[0]?.body).toMatchObject({
      property_id: "123456",
      metric: "sessions",
      days: 28,
    });
  });

  it("affiche l'erreur backend (403 non autorisé)", async () => {
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/metrics/ga4/metrics")) {
        return new Response(JSON.stringify({ sessions: "ga4_sessions" }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (init?.method === "POST") {
        return new Response(
          JSON.stringify({ error: { message: "Service Account non autorisé" } }),
          { status: 403, headers: { "Content-Type": "application/json" } },
        );
      }
      return new Response("{}", { status: 200 });
    }) as typeof fetch;

    render(<Ga4SyncPanel sessionId="s1" />, { wrapper: wrapper() });
    fireEvent.change(screen.getByLabelText("ID de la propriété GA4"), {
      target: { value: "999" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Synchroniser" }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/non autorisé/);
    });
  });
});

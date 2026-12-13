/**
 * Phase F — Tests AlertsClient (fallback + listing).
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AlertsClient } from "./AlertsClient";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

describe("AlertsClient", () => {
  const originalFetch = globalThis.fetch;
  beforeEach(() => {
    vi.restoreAllMocks();
  });
  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("renders fallback when endpoint unavailable (404 → not_found branch)", async () => {
    globalThis.fetch = vi
      .fn()
      .mockResolvedValue(new Response("nf", { status: 404 }));
    render(<AlertsClient />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(screen.getByText(/migration meta 0007/)).toBeInTheDocument();
    });
  });

  it("renders error state on 500 (diagnostic distinct du unavailable)", async () => {
    globalThis.fetch = vi
      .fn()
      .mockResolvedValue(
        new Response('{"detail":"db down"}', {
          status: 500,
          headers: { "Content-Type": "application/json" },
        }),
      );
    render(<AlertsClient />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/db down/);
    });
  });

  it("renders rules list", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          items: [
            {
              id: "r1",
              project_id: null,
              target_session_id: null,
              name: "Drop Googlebot",
              kind: "no_googlebot_h",
              threshold: 0,
              window_hours: 24,
              min_sample_size: 0,
              webhook_url: null,
              webhook_id: null,
              enabled: true,
              cooldown_minutes: 60,
              last_evaluated_at: null,
              last_value: null,
              last_triggered_at: null,
              created_at: "2026-05-01T00:00:00Z",
              updated_at: "2026-05-01T00:00:00Z",
            },
          ],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
    render(<AlertsClient />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(screen.getByText("Drop Googlebot")).toBeInTheDocument();
    });
  });
});

/**
 * Phase 6.5 — Tests MatomoSyncPanel (connecteur Matomo).
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { MatomoSyncPanel } from "./MatomoSyncPanel";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

describe("MatomoSyncPanel", () => {
  const originalFetch = globalThis.fetch;
  beforeEach(() => vi.restoreAllMocks());
  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("synchronise et n'envoie le token qu'en corps POST", async () => {
    const posts: { url: string; body: Record<string, unknown> }[] = [];
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/metrics/matomo/metrics")) {
        return new Response(JSON.stringify({ nb_visits: "matomo_visits" }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (init?.method === "POST" && url.endsWith("/metrics/matomo-sync")) {
        posts.push({ url, body: JSON.parse(String(init.body)) });
        return new Response(
          JSON.stringify({
            metrics: [{ metric: "matomo_visits", kind: "number", urls: 12 }],
            rows_imported: 12,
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

    render(<MatomoSyncPanel sessionId="s1" />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(
        screen.getByRole("option", { name: /matomo_visits/ }),
      ).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("URL de base Matomo"), {
      target: { value: "https://analytics.exemple.com" },
    });
    fireEvent.change(screen.getByLabelText("Token Matomo"), {
      target: { value: "secret" },
    });
    fireEvent.change(screen.getByLabelText("idSite Matomo"), {
      target: { value: "3" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Synchroniser" }));

    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent(/12 URLs synchronisées/);
    });
    // Le token n'est envoyé que dans le corps POST (pas dans l'URL).
    expect(posts[0]?.url).not.toContain("secret");
    expect(posts[0]?.body).toMatchObject({
      base_url: "https://analytics.exemple.com",
      token_auth: "secret",
      site_id: "3",
      metric: "nb_visits",
    });
  });

  it("désactive le bouton tant que URL/token/idSite manquent", () => {
    globalThis.fetch = vi.fn(async () =>
      new Response(JSON.stringify({ nb_visits: "matomo_visits" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    ) as typeof fetch;
    render(<MatomoSyncPanel sessionId="s1" />, { wrapper: wrapper() });
    expect(screen.getByRole("button", { name: "Synchroniser" })).toBeDisabled();
  });
});

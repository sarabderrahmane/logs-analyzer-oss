/**
 * Phase 6.5 étape 3 — Tests SplunkSyncPanel (connecteur Splunk).
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SplunkSyncPanel } from "./SplunkSyncPanel";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

describe("SplunkSyncPanel", () => {
  const originalFetch = globalThis.fetch;
  beforeEach(() => vi.restoreAllMocks());
  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("synchronise et n'envoie le token que dans le corps POST", async () => {
    const posts: { url: string; body: Record<string, unknown> }[] = [];
    globalThis.fetch = vi.fn(
      async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (init?.method === "POST" && url.endsWith("/metrics/splunk-sync")) {
          posts.push({ url, body: JSON.parse(String(init.body)) });
          return new Response(
            JSON.stringify({
              metrics: [{ metric: "splunk_hits", kind: "number", urls: 9 }],
              rows_imported: 9,
              rows_skipped: 0,
            }),
            { status: 201, headers: { "Content-Type": "application/json" } },
          );
        }
        return new Response("{}", {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      },
    ) as typeof fetch;

    render(<SplunkSyncPanel sessionId="s1" />, { wrapper: wrapper() });

    fireEvent.change(screen.getByLabelText("URL de base Splunk"), {
      target: { value: "https://splunk.exemple.com:8089" },
    });
    fireEvent.change(screen.getByLabelText("Token Splunk"), {
      target: { value: "secret-tok" },
    });
    fireEvent.change(screen.getByLabelText("Recherche SPL"), {
      target: { value: "index=web | stats count by url" },
    });
    fireEvent.change(screen.getByLabelText("Champ valeur"), {
      target: { value: "count" },
    });
    fireEvent.change(screen.getByLabelText("Nom de la métrique stockée"), {
      target: { value: "splunk_hits" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Synchroniser" }));

    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent(
        /9 URLs synchronisées/,
      );
    });
    expect(posts[0]?.url).not.toContain("secret-tok");
    expect(posts[0]?.body).toMatchObject({
      base_url: "https://splunk.exemple.com:8089",
      token: "secret-tok",
      search: "index=web | stats count by url",
      url_field: "url",
      value_field: "count",
      metric_name: "splunk_hits",
    });
  });

  it("désactive le bouton tant que les champs requis manquent", () => {
    globalThis.fetch = vi.fn(
      async () =>
        new Response("{}", {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
    ) as typeof fetch;
    render(<SplunkSyncPanel sessionId="s1" />, { wrapper: wrapper() });
    expect(
      screen.getByRole("button", { name: "Synchroniser" }),
    ).toBeDisabled();
  });
});

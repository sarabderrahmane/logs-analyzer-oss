/**
 * Phase 6.5 étape 3 — Tests BigQuerySyncPanel (connecteur BigQuery).
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { BigQuerySyncPanel } from "./BigQuerySyncPanel";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

describe("BigQuerySyncPanel", () => {
  const originalFetch = globalThis.fetch;
  beforeEach(() => vi.restoreAllMocks());
  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("synchronise et POST la requête sans l'exposer dans l'URL", async () => {
    const posts: { url: string; body: Record<string, unknown> }[] = [];
    globalThis.fetch = vi.fn(
      async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (init?.method === "POST" && url.endsWith("/metrics/bigquery-sync")) {
          posts.push({ url, body: JSON.parse(String(init.body)) });
          return new Response(
            JSON.stringify({
              metrics: [{ metric: "bq_clicks", kind: "number", urls: 5 }],
              rows_imported: 5,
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

    render(<BigQuerySyncPanel sessionId="s1" />, { wrapper: wrapper() });

    fireEvent.change(screen.getByLabelText("Projet BigQuery"), {
      target: { value: "mon-projet" },
    });
    fireEvent.change(screen.getByLabelText("Requête BigQuery"), {
      target: { value: "SELECT page AS url, clicks FROM `d.t`" },
    });
    fireEvent.change(screen.getByLabelText("Colonne valeur"), {
      target: { value: "clicks" },
    });
    fireEvent.change(screen.getByLabelText("Nom de la métrique stockée"), {
      target: { value: "bq_clicks" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Synchroniser" }));

    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent(
        /5 URLs synchronisées/,
      );
    });
    expect(posts[0]?.url).not.toContain("SELECT");
    expect(posts[0]?.body).toMatchObject({
      project_id: "mon-projet",
      query: "SELECT page AS url, clicks FROM `d.t`",
      url_column: "url",
      value_column: "clicks",
      metric_name: "bq_clicks",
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
    render(<BigQuerySyncPanel sessionId="s1" />, { wrapper: wrapper() });
    expect(
      screen.getByRole("button", { name: "Synchroniser" }),
    ).toBeDisabled();
  });
});

/**
 * Phase 6.2 — Tests UrlMetricsClient (catalogue, import, suppression).
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { UrlMetricsClient } from "./UrlMetricsClient";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

const CATALOG = [
  {
    metric: "marge",
    kind: "number",
    urls: 1200,
    min_value: 2.5,
    max_value: 89,
    imported_at: "2026-07-13 10:00:00",
    source_file: "marges.csv",
  },
  {
    metric: "categorie",
    kind: "text",
    urls: 1180,
    min_value: null,
    max_value: null,
    imported_at: "2026-07-13 10:00:00",
    source_file: "marges.csv",
  },
];

describe("UrlMetricsClient", () => {
  const originalFetch = globalThis.fetch;
  beforeEach(() => {
    vi.restoreAllMocks();
  });
  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("affiche le catalogue avec types et bornes", async () => {
    globalThis.fetch = vi.fn(async () =>
      new Response(JSON.stringify(CATALOG), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    ) as typeof fetch;
    render(<UrlMetricsClient sessionId="s1" />, { wrapper: wrapper() });

    await waitFor(() => {
      expect(screen.getByText("marge")).toBeInTheDocument();
    });
    expect(screen.getByText("numérique")).toBeInTheDocument();
    expect(screen.getByText("texte")).toBeInTheDocument();
    expect(screen.getByText(/2,5 – 89/)).toBeInTheDocument();
  });

  it("état vide + import CSV réussi", async () => {
    let imported = false;
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (init?.method === "POST" && url.endsWith("/metrics/import")) {
        imported = true;
        return new Response(
          JSON.stringify({
            metrics: CATALOG,
            rows_imported: 2380,
            rows_skipped: 3,
          }),
          { status: 201, headers: { "Content-Type": "application/json" } },
        );
      }
      return new Response(JSON.stringify(imported ? CATALOG : []), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }) as typeof fetch;

    render(<UrlMetricsClient sessionId="s1" />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(screen.getByText(/Aucune métrique externe/)).toBeInTheDocument();
    });

    const input = screen.getByLabelText("Fichier CSV de métriques");
    const file = new File(["url,marge\n/a,10\n"], "marges.csv", {
      type: "text/csv",
    });
    fireEvent.change(input, { target: { files: [file] } });

    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent(
        /2[\s ]380 valeurs importées/,
      );
    });
    expect(screen.getByRole("status")).toHaveTextContent(
      /3 ligne\(s\) sans URL ignorée\(s\)/,
    );
    await waitFor(() => {
      expect(screen.getByText("marge")).toBeInTheDocument();
    });
  });

  it("import en échec → message d'erreur du backend", async () => {
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "POST") {
        return new Response(
          JSON.stringify({
            error: { message: "CSV must contain a 'url' column" },
          }),
          { status: 422, headers: { "Content-Type": "application/json" } },
        );
      }
      return new Response("[]", {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }) as typeof fetch;

    render(<UrlMetricsClient sessionId="s1" />, { wrapper: wrapper() });
    const input = await screen.findByLabelText("Fichier CSV de métriques");
    fireEvent.change(input, {
      target: { files: [new File(["x"], "bad.csv", { type: "text/csv" })] },
    });

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        /CSV must contain a 'url' column/,
      );
    });
  });

  it("suppression en deux clics", async () => {
    const deletes: string[] = [];
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (init?.method === "DELETE") {
        deletes.push(url);
        return new Response(null, { status: 204 });
      }
      return new Response(JSON.stringify(deletes.length ? [] : CATALOG), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }) as typeof fetch;

    render(<UrlMetricsClient sessionId="s1" />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(screen.getByText("marge")).toBeInTheDocument();
    });

    const [firstDelete] = screen.getAllByRole("button", { name: "Supprimer" });
    fireEvent.click(firstDelete!);
    expect(deletes).toHaveLength(0); // 1er clic = confirmation seulement
    fireEvent.click(screen.getByRole("button", { name: "Confirmer ?" }));
    await waitFor(() => {
      expect(deletes).toHaveLength(1);
    });
    expect(deletes[0]).toContain("/metrics/marge");
  });
});

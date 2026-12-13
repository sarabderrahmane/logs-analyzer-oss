/**
 * T-F-53 — Tests SqlExplorerClient.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SqlExplorerClient } from "./SqlExplorerClient";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

describe("SqlExplorerClient", () => {
  const originalFetch = globalThis.fetch;
  beforeEach(() => {
    vi.restoreAllMocks();
    if (typeof window !== "undefined") {
      window.localStorage.clear();
    }
  });
  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("renders editor + run button by default", () => {
    render(<SqlExplorerClient sessionId="s1" />, { wrapper: wrapper() });
    expect(screen.getByLabelText(/Éditeur SQL/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Exécuter/ })).toBeInTheDocument();
  });

  it("posts SQL and renders results table", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          columns: ["url", "hits"],
          rows: [["/page", 100]],
          elapsed_ms: 12,
          row_count: 1,
        }),
        {
          status: 200,
          headers: { "Content-Type": "application/json" },
        },
      ),
    );
    render(<SqlExplorerClient sessionId="s1" />, { wrapper: wrapper() });
    fireEvent.click(screen.getByRole("button", { name: /Exécuter/ }));
    await waitFor(() => {
      expect(screen.getByText("/page")).toBeInTheDocument();
    });
    expect(screen.getByText("100")).toBeInTheDocument();
  });

  it("renders 403 message when SQL console disabled", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "disabled" }), {
        status: 403,
        headers: { "Content-Type": "application/json" },
      }),
    );
    render(<SqlExplorerClient sessionId="s1" />, { wrapper: wrapper() });
    fireEvent.click(screen.getByRole("button", { name: /Exécuter/ }));
    await waitFor(() => {
      expect(
        screen.getByText(/Console SQL désactivée/),
      ).toBeInTheDocument();
    });
  });
});

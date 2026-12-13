/**
 * T-F-45 — Tests AnnotationsClient.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AnnotationsClient } from "./AnnotationsClient";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

describe("AnnotationsClient", () => {
  const originalFetch = globalThis.fetch;
  beforeEach(() => {
    vi.restoreAllMocks();
  });
  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("renders existing annotations", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          items: [
            {
              id: "a1",
              day: "2026-04-15",
              label: "Migration HTTPS",
              kind: "release",
              note: "Switch entièrement HTTPS",
            },
          ],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
    render(<AnnotationsClient sessionId="s1" />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(screen.getByText("Migration HTTPS")).toBeInTheDocument();
    });
    // "release" appears in both <option> and badge — at least 2
    expect(screen.getAllByText("release").length).toBeGreaterThanOrEqual(2);
  });

  it("renders empty state with no annotations", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ items: [] }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    render(<AnnotationsClient sessionId="s1" />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(
        screen.getByText(/Aucune annotation pour cette session/),
      ).toBeInTheDocument();
    });
  });

  it("requires label before submit", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ items: [] }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    render(<AnnotationsClient sessionId="s1" />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(
        screen.getByText(/Aucune annotation pour cette session/),
      ).toBeInTheDocument();
    });
    // button is disabled because the label input has the `required` attribute
    // and nothing is filled — the form should not submit
    const labelInput = screen.getByPlaceholderText(/Migration/);
    expect(labelInput).toBeRequired();
  });

  it("warns user when backend not available", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response("nf", { status: 404 }),
    );
    render(<AnnotationsClient sessionId="s1" />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(
        screen.getByText(/Backend Phase 3 non livré/),
      ).toBeInTheDocument();
    });
  });

  it("creates an annotation on submit", async () => {
    let calls = 0;
    globalThis.fetch = vi.fn().mockImplementation(async (url, init) => {
      calls += 1;
      if (init?.method === "POST") {
        return new Response(
          JSON.stringify({
            id: "new",
            day: "2026-04-29",
            label: "Test",
            kind: "release",
          }),
          { status: 201, headers: { "Content-Type": "application/json" } },
        );
      }
      return new Response(
        JSON.stringify({
          items:
            calls > 2
              ? [
                  {
                    id: "new",
                    day: "2026-04-29",
                    label: "Test",
                    kind: "release",
                  },
                ]
              : [],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    });
    render(<AnnotationsClient sessionId="s1" />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(screen.getByPlaceholderText(/Migration/)).toBeInTheDocument();
    });
    fireEvent.change(screen.getByPlaceholderText(/Migration/), {
      target: { value: "Test" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Ajouter/ }));
    await waitFor(() => {
      expect(screen.getByText("Test")).toBeInTheDocument();
    });
  });
});

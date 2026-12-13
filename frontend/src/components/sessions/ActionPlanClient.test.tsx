import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ActionPlanClient } from "./ActionPlanClient";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

describe("ActionPlanClient", () => {
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("renders actionable insights and updates status", async () => {
    const fetchMock = vi.fn().mockImplementation((url: string, init?: RequestInit) => {
      if (init?.method === "PUT") {
        return Promise.resolve(
          new Response(JSON.stringify({ insight_key: "k1", status: "resolved" }), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }
      return Promise.resolve(
        new Response(
          JSON.stringify({
            total: 1,
            items: [
              {
                id: "1",
                insight_key: "k1",
                severity: "major",
                pattern: "crawl_quality_waste",
                title: "Crawl sur pages non-indexables",
                summary: "Hits Googlebot sur URLs noindex.",
                score: 70,
                status: "todo",
                status_note: "ancienne note",
                evidence: {
                  impact: "high",
                  effort: "low",
                  sample_pages: [{ url: "/produits/a", indexable: false }],
                  recommended_actions: ["Retirer les pages noindex du sitemap"],
                },
              },
              {
                id: "2",
                insight_key: "k2",
                severity: "major",
                pattern: "gsc_crawl_waste",
                title: "Crawl sans clics",
                summary: "Hits sans clics.",
                score: 60,
                status: "ignored",
                evidence: {
                  impact: "medium",
                  effort: "medium",
                  sample_pages: [{ url: "/blog/b", indexable: true }],
                  recommended_actions: ["Reduire les liens internes"],
                },
              },
            ],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );
    });
    globalThis.fetch = fetchMock as typeof fetch;

    render(<ActionPlanClient sessionId="s1" />, { wrapper: wrapper() });

    await waitFor(() => {
      expect(screen.getByText("Crawl sur pages non-indexables")).toBeInTheDocument();
    });
    expect(screen.getByText("Retirer les pages noindex du sitemap")).toBeInTheDocument();
    expect(screen.getByText("2 / 2 actions")).toBeInTheDocument();
    expect(screen.getByText("CSV").closest("a")).toHaveAttribute(
      "href",
      "/api/v1/sessions/s1/action-plan/export?format=csv&status=all",
    );

    fireEvent.change(screen.getByLabelText("Statut"), { target: { value: "todo" } });
    expect(screen.queryByText("Crawl sans clics")).not.toBeInTheDocument();
    expect(screen.getByText("1 / 2 actions")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Marquer Resolu" }));
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/sessions/s1/insights/statuses",
        expect.objectContaining({
          method: "PUT",
          body: JSON.stringify({
            insight_keys: ["k1"],
            status: "resolved",
            note: null,
          }),
        }),
      );
    });

    fireEvent.change(screen.getByLabelText("Note"), {
      target: { value: "nouvelle note" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Enregistrer la note" }));
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/sessions/s1/insights/k1/status",
        expect.objectContaining({
          method: "PUT",
          body: JSON.stringify({ status: "todo", note: "nouvelle note" }),
        }),
      );
    });

    fireEvent.click(screen.getByRole("button", { name: "Resolu" }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/sessions/s1/insights/k1/status",
        expect.objectContaining({ method: "PUT" }),
      );
    });
  }, 15000);

  it("filters action plan and export links with segment params", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          total: 2,
          items: [
            {
              id: "1",
              insight_key: "k1",
              severity: "major",
              pattern: "crawl_quality_waste",
              title: "Crawl sur fiches produits",
              summary: "Hits Googlebot sur URLs produits.",
              score: 70,
              status: "todo",
              evidence: {
                impact: "high",
                effort: "low",
                sample_pages: [{ url: "/produits/a", indexable: false }],
                recommended_actions: ["Corriger les fiches produits"],
              },
            },
            {
              id: "2",
              insight_key: "k2",
              severity: "major",
              pattern: "gsc_crawl_waste",
              title: "Crawl sur blog",
              summary: "Hits sans clics.",
              score: 60,
              status: "todo",
              evidence: {
                impact: "medium",
                effort: "medium",
                sample_pages: [{ url: "/blog/b", indexable: true }],
                recommended_actions: ["Reduire les liens internes"],
              },
            },
          ],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    ) as typeof fetch;

    render(
      <ActionPlanClient sessionId="s1" segmentParams={{ section: "produits" }} />,
      { wrapper: wrapper() },
    );

    await waitFor(() => {
      expect(screen.getByText("Crawl sur fiches produits")).toBeInTheDocument();
    });
    expect(screen.queryByText("Crawl sur blog")).not.toBeInTheDocument();
    expect(screen.getByText("1 / 1 actions")).toBeInTheDocument();
    expect(screen.getByText("CSV").closest("a")).toHaveAttribute(
      "href",
      "/api/v1/sessions/s1/action-plan/export?section=produits&format=csv&status=all",
    );
  });
});

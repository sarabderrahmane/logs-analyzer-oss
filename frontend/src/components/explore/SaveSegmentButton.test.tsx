import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { SaveSegmentButton } from "./SaveSegmentButton";
import {
  addCondition,
  emptyQueryState,
  updateCondition,
  type QueryState,
} from "@/lib/queryBuilder/types";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

function stateWithSection(value: string): QueryState {
  let s = emptyQueryState();
  const gid = s.groups[0].id;
  s = addCondition(s, gid);
  s = updateCondition(s, gid, s.groups[0].conditions[0].id, {
    field: "section",
    operator: "eq",
    value,
  });
  return s;
}

describe("SaveSegmentButton (Data Explorer 6.1)", () => {
  const originalFetch = globalThis.fetch;
  afterEach(() => {
    globalThis.fetch = originalFetch;
    vi.clearAllMocks();
  });

  it("désactive le bouton quand aucun périmètre n'est exprimé", () => {
    render(<SaveSegmentButton sessionId="s1" state={emptyQueryState()} />, {
      wrapper: wrapper(),
    });
    expect(
      screen.getByRole("button", { name: /Enregistrer comme segment/i }),
    ).toBeDisabled();
  });

  it("ouvre le dialog et POST le segment avec périmètre + portée", async () => {
    const user = userEvent.setup();
    const bodies: Array<Record<string, unknown>> = [];
    const fetchMock = vi.fn(async (input, init) => {
      const url = typeof input === "string" ? input : (input as Request).url;
      const method = (
        (typeof input !== "string" && (input as Request).method) ||
        init?.method ||
        "GET"
      ).toUpperCase();
      if (url.includes("/segments") && method === "POST") {
        bodies.push(JSON.parse(String(init?.body ?? "{}")));
        return new Response(
          JSON.stringify({
            id: "seg-1",
            name: "Produit",
            description: null,
            scope: "project",
            session_id: null,
            project_id: "p1",
            params: { section: "produit" },
            version: 1,
            created_by: null,
            created_at: "2026-07-15T00:00:00Z",
            updated_at: "2026-07-15T00:00:00Z",
          }),
          { status: 201 },
        );
      }
      return new Response("{}", { status: 200 });
    });
    globalThis.fetch = fetchMock as unknown as typeof fetch;

    render(
      <SaveSegmentButton sessionId="s1" state={stateWithSection("produit")} />,
      { wrapper: wrapper() },
    );

    await user.click(
      screen.getByRole("button", { name: /Enregistrer comme segment/i }),
    );
    // Le périmètre est prévisualisé dans le dialog.
    expect(await screen.findByText("section produit")).toBeInTheDocument();

    await user.type(
      screen.getByPlaceholderText(/Pages produit indexables/i),
      "Produit",
    );
    await user.click(screen.getByLabelText(/Projet/i));
    await user.click(screen.getByRole("button", { name: /^Enregistrer$/i }));

    await waitFor(() => {
      expect(bodies).toHaveLength(1);
    });
    expect(bodies[0]).toMatchObject({
      name: "Produit",
      scope: "project",
      params: { section: "produit" },
    });
  });
});

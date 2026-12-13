import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { LoadSegmentMenu } from "./LoadSegmentMenu";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

const SEGMENT = {
  id: "seg-1",
  name: "Pages produit",
  description: null,
  scope: "project",
  session_id: null,
  project_id: "p1",
  params: { section: "produit", status_min: 200, status_max: 299 },
  version: 1,
  created_by: null,
  created_at: "2026-07-15T00:00:00Z",
  updated_at: "2026-07-15T00:00:00Z",
};

describe("LoadSegmentMenu (Data Explorer 6.1)", () => {
  const originalFetch = globalThis.fetch;
  afterEach(() => {
    globalThis.fetch = originalFetch;
    vi.clearAllMocks();
  });

  it("liste les segments et matérialise le périmètre dans le builder", async () => {
    const user = userEvent.setup();
    globalThis.fetch = vi.fn(async (input) => {
      const url = typeof input === "string" ? input : (input as Request).url;
      if (url.includes("/segments")) {
        return new Response(JSON.stringify([SEGMENT]), { status: 200 });
      }
      return new Response("{}", { status: 200 });
    }) as unknown as typeof fetch;

    const onApply = vi.fn();
    render(<LoadSegmentMenu sessionId="s1" onApply={onApply} />, {
      wrapper: wrapper(),
    });

    await waitFor(() => screen.getByText("Pages produit"));
    await user.click(
      screen.getByRole("menuitem", { name: /Charger le segment Pages produit/i }),
    );

    expect(onApply).toHaveBeenCalledTimes(1);
    const state = onApply.mock.calls[0][0];
    const fields = state.groups[0].conditions.map(
      (c: { field: string }) => c.field,
    );
    expect(fields).toEqual(expect.arrayContaining(["section", "status"]));
  });

  it("affiche un message quand aucun segment n'existe", async () => {
    globalThis.fetch = vi.fn(async (input) => {
      const url = typeof input === "string" ? input : (input as Request).url;
      if (url.includes("/segments")) {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      return new Response("{}", { status: 200 });
    }) as unknown as typeof fetch;

    render(<LoadSegmentMenu sessionId="s1" onApply={() => {}} />, {
      wrapper: wrapper(),
    });
    expect(await screen.findByText(/Aucun segment nommé/i)).toBeInTheDocument();
  });
});

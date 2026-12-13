import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SavedViewsMenu } from "./SavedViewsMenu";
import {
  addCondition,
  emptyQueryState,
  updateCondition,
} from "@/lib/queryBuilder/types";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

const VIEW_A = {
  id: "v1",
  session_id: "s1",
  name: "PDP 5xx",
  endpoint: "/sessions/{session_id}/top-urls",
  params: {
    queryState: { ...emptyQueryState() },
    backendParams: { bot_family: "googlebot", status_min: 500 },
    scope: "session",
    kind: "segment",
    version: 2,
  },
  created_by: null,
  created_at: "2026-04-29T10:00:00Z",
  updated_at: "2026-04-29T10:00:00Z",
};

describe("SavedViewsMenu (T-F-30)", () => {
  const originalFetch = globalThis.fetch;
  beforeEach(() => {
    // default mock: empty list
    globalThis.fetch = vi.fn(async (input, init) => {
      const url = typeof input === "string" ? input : (input as Request).url;
      const method = (
        (typeof input !== "string" && (input as Request).method) ||
        init?.method ||
        "GET"
      ).toUpperCase();
      if (url.includes("/views") && method === "GET") {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      return new Response("{}", { status: 200 });
    }) as unknown as typeof fetch;
  });
  afterEach(() => {
    globalThis.fetch = originalFetch;
    vi.clearAllMocks();
  });

  it("renders the menu trigger and exposes role=menu", async () => {
    render(
      <SavedViewsMenu
        sessionId="s1"
        currentState={emptyQueryState()}
        onApply={() => {}}
      />,
      { wrapper: wrapper() },
    );
    expect(screen.getByText(/Vues sauvegardées/i)).toBeInTheDocument();
    // The role=menu container exists (always rendered inside details)
    expect(
      screen.getByRole("menu", { name: /Vues sauvegardées/i }),
    ).toBeInTheDocument();
  });

  it("lists views from backend", async () => {
    globalThis.fetch = vi.fn(async (input) => {
      const url = typeof input === "string" ? input : (input as Request).url;
      if (url.includes("/views")) {
        return new Response(JSON.stringify([VIEW_A]), { status: 200 });
      }
      return new Response("{}", { status: 200 });
    }) as unknown as typeof fetch;
    render(
      <SavedViewsMenu
        sessionId="s1"
        currentState={emptyQueryState()}
        onApply={() => {}}
      />,
      { wrapper: wrapper() },
    );
    await waitFor(() => {
      expect(screen.getByText("PDP 5xx")).toBeInTheDocument();
    });
    expect(screen.getByText("googlebot - HTTP 500-*")).toBeInTheDocument();
  });

  it("calls onApply when a view is clicked", async () => {
    const user = userEvent.setup();
    globalThis.fetch = vi.fn(async (input) => {
      const url = typeof input === "string" ? input : (input as Request).url;
      if (url.includes("/views")) {
        return new Response(JSON.stringify([VIEW_A]), { status: 200 });
      }
      return new Response("{}", { status: 200 });
    }) as unknown as typeof fetch;
    const onApply = vi.fn();
    render(
      <SavedViewsMenu
        sessionId="s1"
        currentState={emptyQueryState()}
        onApply={onApply}
      />,
      { wrapper: wrapper() },
    );
    await waitFor(() => screen.getByText("PDP 5xx"));
    await user.click(screen.getByText("PDP 5xx"));
    expect(onApply).toHaveBeenCalledTimes(1);
    expect(onApply.mock.calls[0][0].groups).toBeDefined();
  });

  it("opens the save dialog and posts a new view", async () => {
    const user = userEvent.setup();
    let currentState = emptyQueryState();
    const gid = currentState.groups[0].id;
    currentState = addCondition(currentState, gid);
    currentState = updateCondition(
      currentState,
      gid,
      currentState.groups[0].conditions[0].id,
      { field: "bot", operator: "eq", value: "googlebot" },
    );
    const postBodies: Array<Record<string, unknown>> = [];
    const fetchMock = vi.fn(async (input, init) => {
      const url = typeof input === "string" ? input : (input as Request).url;
      const method = (
        (typeof input !== "string" && (input as Request).method) ||
        init?.method ||
        "GET"
      ).toUpperCase();
      if (url.includes("/views") && method === "GET") {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      if (url.includes("/views") && method === "POST") {
        postBodies.push(
          typeof input !== "string"
            ? await (input as Request).clone().json()
            : JSON.parse(String(init?.body ?? "{}")),
        );
        return new Response(
          JSON.stringify({
            id: "v-new",
            session_id: "s1",
            name: "Test",
            endpoint: "/sessions/{session_id}/top-urls",
            params: { queryState: emptyQueryState() },
            created_at: "2026-04-29T10:00:00Z",
            updated_at: "2026-04-29T10:00:00Z",
          }),
          { status: 201 },
        );
      }
      return new Response("{}", { status: 200 });
    });
    globalThis.fetch = fetchMock as unknown as typeof fetch;
    render(
      <SavedViewsMenu
        sessionId="s1"
        currentState={currentState}
        onApply={() => {}}
      />,
      { wrapper: wrapper() },
    );
    const saveBtn = await screen.findByRole("button", {
      name: /Sauvegarder la vue actuelle/i,
    });
    await user.click(saveBtn);
    // dialog visible (we render unconditionally if open)
    const nameInput = await screen.findByPlaceholderText(/PDP Googlebot 5xx/i);
    await user.type(nameInput, "Test");
    const submit = screen.getByRole("button", { name: /Enregistrer/i });
    await user.click(submit);
    await waitFor(() => {
      const calls = fetchMock.mock.calls.filter(([input, init]) => {
        const m = (
          (typeof input !== "string" && (input as Request)?.method) ||
          (init as RequestInit | undefined)?.method ||
          "GET"
        ).toUpperCase();
        return m === "POST";
      });
      expect(calls.length).toBeGreaterThanOrEqual(1);
      const params = postBodies[0].params as Record<string, unknown>;
      expect(params.backendParams).toEqual({ bot_family: "googlebot" });
      expect(params.kind).toBe("segment");
      expect(params.version).toBe(2);
    });
  });

  it("deletes a view via the trash button", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn(async (input, init) => {
      const url = typeof input === "string" ? input : (input as Request).url;
      const method = (
        (typeof input !== "string" && (input as Request).method) ||
        init?.method ||
        "GET"
      ).toUpperCase();
      if (url.includes("/views/v1") && method === "DELETE") {
        return new Response(null, { status: 204 });
      }
      if (url.includes("/views")) {
        return new Response(JSON.stringify([VIEW_A]), { status: 200 });
      }
      return new Response("{}", { status: 200 });
    });
    globalThis.fetch = fetchMock as unknown as typeof fetch;
    render(
      <SavedViewsMenu
        sessionId="s1"
        currentState={emptyQueryState()}
        onApply={() => {}}
      />,
      { wrapper: wrapper() },
    );
    await waitFor(() => screen.getByText("PDP 5xx"));
    const deleteBtn = screen.getByRole("button", {
      name: /Supprimer la vue PDP 5xx/i,
    });
    await user.click(deleteBtn);
    await waitFor(() => {
      const calls = fetchMock.mock.calls.filter(([input, init]) => {
        const m = (
          (typeof input !== "string" && (input as Request)?.method) ||
          (init as RequestInit | undefined)?.method ||
          "GET"
        ).toUpperCase();
        return m === "DELETE";
      });
      expect(calls.length).toBeGreaterThanOrEqual(1);
    });
  });
});

/**
 * T-F-43 — Tests AiBotsTabs.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AiBotsTabs } from "./AiBotsTabs";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

describe("AiBotsTabs", () => {
  const originalFetch = globalThis.fetch;
  beforeEach(() => {
    vi.restoreAllMocks();
  });
  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("renders 4 tabs with coverage active by default", () => {
    globalThis.fetch = vi.fn().mockResolvedValue(new Response("nf", { status: 404 }));
    render(<AiBotsTabs sessionId="s1" />, { wrapper: wrapper() });
    const tabs = screen.getAllByRole("tab");
    expect(tabs).toHaveLength(4);
    expect(tabs[0]!.getAttribute("aria-selected")).toBe("true");
    expect(tabs[1]!.getAttribute("aria-selected")).toBe("false");
  });

  it("switches tab on click", () => {
    globalThis.fetch = vi.fn().mockResolvedValue(new Response("nf", { status: 404 }));
    render(<AiBotsTabs sessionId="s1" />, { wrapper: wrapper() });
    const compTab = screen.getByRole("tab", { name: "Compliance" });
    fireEvent.click(compTab);
    expect(compTab.getAttribute("aria-selected")).toBe("true");
  });

  it("renders unavailable fallback when endpoint is 404", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue(new Response("nf", { status: 404 }));
    render(<AiBotsTabs sessionId="s1" />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(screen.getByText(/Endpoint pas encore disponible/)).toBeInTheDocument();
    });
  });

  it("renders coverage list when endpoint responds", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          items: [{ bot: "gptbot", hits: 200, unique_urls: 30, top_section: "/blog" }],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
    render(<AiBotsTabs sessionId="s1" />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(screen.getByText("gptbot")).toBeInTheDocument();
    });
  });
});

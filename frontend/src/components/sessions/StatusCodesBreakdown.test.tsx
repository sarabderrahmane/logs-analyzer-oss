import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { StatusCodesBreakdown } from "./StatusCodesBreakdown";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

describe("StatusCodesBreakdown (T-F-22)", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.clearAllMocks();
  });

  it("buckets codes by class and renders counts", async () => {
    const payload = { "200": 800, "301": 50, "404": 30, "500": 20 };
    (globalThis.fetch as ReturnType<typeof vi.fn>).mockResolvedValue(
      new Response(JSON.stringify(payload), { status: 200 }),
    );
    const W = wrapper();
    render(
      <W>
        <StatusCodesBreakdown sessionId="s1" />
      </W>,
    );
    await waitFor(() =>
      expect(screen.getAllByText(/Success|2xx/i).length).toBeGreaterThan(0),
    );
    const text = document.body.textContent ?? "";
    expect(text).toContain("88.9");
    expect(text).toContain("800");
  });

  it("forwards active segment params", async () => {
    const payload = { "500": 20 };
    const fetchMock = globalThis.fetch as ReturnType<typeof vi.fn>;
    fetchMock.mockResolvedValue(
      new Response(JSON.stringify(payload), { status: 200 }),
    );
    const W = wrapper();
    render(
      <W>
        <StatusCodesBreakdown
          sessionId="s1"
          segmentParams={{ bot_family: "googlebot", status_min: 500 }}
        />
      </W>,
    );
    await waitFor(() =>
      expect(screen.getAllByText("20").length).toBeGreaterThan(0),
    );
    const url = String(fetchMock.mock.calls[0][0]);
    expect(url).toContain("bot_family=googlebot");
    expect(url).toContain("status_min=500");
  });

  it("renders empty state when total = 0", async () => {
    (globalThis.fetch as ReturnType<typeof vi.fn>).mockResolvedValue(
      new Response("{}", { status: 200 }),
    );
    const W = wrapper();
    render(
      <W>
        <StatusCodesBreakdown sessionId="s1" />
      </W>,
    );
    await waitFor(() =>
      expect(screen.getByText(/Aucun status code/i)).toBeInTheDocument(),
    );
  });
});

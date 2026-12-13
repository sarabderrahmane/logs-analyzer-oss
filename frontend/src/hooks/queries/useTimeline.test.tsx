import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useTimeline } from "./useTimeline";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

describe("useTimeline (T-F-16)", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.clearAllMocks();
  });

  it("fetches timeline rows", async () => {
    const payload = [
      { day: "2026-04-01", hits: 12 },
      { day: "2026-04-02", hits: 18 },
    ];
    (globalThis.fetch as ReturnType<typeof vi.fn>).mockResolvedValue(
      new Response(JSON.stringify(payload), { status: 200 }),
    );
    const { result } = renderHook(
      () => useTimeline("s1", { bot_family: "googlebot" }),
      { wrapper: wrapper() },
    );
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data).toHaveLength(2);
  });

  it("includes bot_family in URL query string", async () => {
    const fetchMock = globalThis.fetch as ReturnType<typeof vi.fn>;
    fetchMock.mockResolvedValue(new Response("[]", { status: 200 }));
    renderHook(() => useTimeline("s1", { bot_family: "gptbot" }), {
      wrapper: wrapper(),
    });
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    const arg = fetchMock.mock.calls[0][0];
    const calledUrl =
      typeof arg === "string" ? arg : (arg as Request).url ?? String(arg);
    expect(calledUrl).toContain("bot_family=gptbot");
  });
});

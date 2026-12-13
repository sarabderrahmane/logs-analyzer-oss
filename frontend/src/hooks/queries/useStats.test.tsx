import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useStats } from "./useStats";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

describe("useStats (T-F-16)", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.clearAllMocks();
  });

  it("fetches stats summary", async () => {
    const payload = {
      total_hits: 100,
      unique_urls: 50,
      googlebot_hits: 80,
      ai_bot_hits: 5,
      spoofed_hits: 0,
      humans_hits: 15,
      window_start: null,
      window_end: null,
    };
    (globalThis.fetch as ReturnType<typeof vi.fn>).mockResolvedValue(
      new Response(JSON.stringify(payload), { status: 200 }),
    );
    const { result } = renderHook(() => useStats("s1"), { wrapper: wrapper() });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data).toMatchObject({ total_hits: 100 });
  });

  it("is disabled when id is empty", () => {
    const { result } = renderHook(() => useStats(""), { wrapper: wrapper() });
    expect(result.current.fetchStatus).toBe("idle");
  });
});

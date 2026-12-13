import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useBots } from "./useBots";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

describe("useBots (T-F-16)", () => {
  const originalFetch = globalThis.fetch;
  beforeEach(() => {
    globalThis.fetch = vi.fn() as unknown as typeof fetch;
  });
  afterEach(() => {
    globalThis.fetch = originalFetch;
    vi.clearAllMocks();
  });

  it("fetches bot rows", async () => {
    const payload = [
      {
        bot_family: "googlebot",
        hits: 1000,
        verified: 950,
        spoofed: 50,
        avg_response_ms: 200,
      },
    ];
    (globalThis.fetch as ReturnType<typeof vi.fn>).mockResolvedValue(
      new Response(JSON.stringify(payload), { status: 200 }),
    );
    const { result } = renderHook(() => useBots("s1"), { wrapper: wrapper() });
    await waitFor(() =>
      expect(result.current.isLoading).toBe(false),
    );
    if (result.current.error) throw result.current.error;
    expect(result.current.data).toHaveLength(1);
    expect(result.current.data?.[0].bot_family).toBe("googlebot");
  });
});

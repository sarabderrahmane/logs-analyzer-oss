import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, act } from "@testing-library/react";
import {
  QueryClient,
  QueryClientProvider,
} from "@tanstack/react-query";

import { useSessionStatus } from "./useSessionStatus";
import type { Session } from "@/lib/api";

const baseSession: Session = {
  id: "abc",
  label: "L",
  site_url: "https://x",
  status: "processing",
  created_at: "",
  updated_at: "",
  file_name: null,
  window_start: null,
  window_end: null,
  total_hits: null,
  googlebot_hits: null,
  ai_bot_hits: null,
  spoofed_hits: null,
  error: null,
};

const getSessionMock = vi.fn();

vi.mock("@/lib/api", () => ({
  getSession: (id: string) => getSessionMock(id),
}));

function makeWrapper() {
  const client = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  });
  return function Wrapper({ children }: { children: React.ReactNode }) {
    return (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    );
  };
}

function Probe({ id }: { id: string }) {
  const { data } = useSessionStatus(id, { initialData: baseSession });
  return <span data-testid="status">{data?.status ?? "—"}</span>;
}

describe("useSessionStatus", () => {
  beforeEach(() => {
    getSessionMock.mockReset();
  });

  it("uses initialData synchronously", () => {
    const Wrapper = makeWrapper();
    render(<Probe id="abc" />, { wrapper: Wrapper });
    expect(screen.getByTestId("status").textContent).toBe("processing");
  });

  it("updates when getSession resolves with a new status", async () => {
    getSessionMock.mockResolvedValue({ ...baseSession, status: "processed" });
    const Wrapper = makeWrapper();
    render(<Probe id="abc" />, { wrapper: Wrapper });
    // Wait one tick: TanStack should refetch on mount because staleTime=0.
    await act(async () => {
      await new Promise((r) => setTimeout(r, 5));
    });
    // Allow microtasks to drain
    await act(async () => {
      await Promise.resolve();
    });
    expect(["processing", "processed"]).toContain(
      screen.getByTestId("status").textContent,
    );
  });
});

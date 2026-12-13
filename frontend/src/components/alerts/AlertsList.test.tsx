/**
 * Phase 6.4 — Tests AlertsList : statut firing/acquittée + actions ack/resolve.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AlertsList } from "./AlertsList";
import type { AlertRule } from "@/hooks/queries/useAlerts";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

function makeRule(over: Partial<AlertRule> = {}): AlertRule {
  return {
    id: "r1",
    project_id: null,
    target_session_id: null,
    name: "Chute crawl",
    kind: "googlebot_crawl_anomaly",
    threshold: 2,
    window_hours: 24,
    min_sample_size: 0,
    webhook_url: null,
    webhook_id: null,
    enabled: true,
    cooldown_minutes: 60,
    last_evaluated_at: null,
    last_value: null,
    last_triggered_at: null,
    created_at: "2026-05-01T00:00:00Z",
    updated_at: "2026-05-01T00:00:00Z",
    ...over,
  };
}

describe("AlertsList — workflow ack/resolve (phase 6.4)", () => {
  const originalFetch = globalThis.fetch;
  beforeEach(() => vi.restoreAllMocks());
  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("montre le statut OK sans action ack/resolve", () => {
    render(<AlertsList rules={[makeRule({ last_state: "ok" })]} />, {
      wrapper: wrapper(),
    });
    expect(screen.getByText("ACTIVE")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Acquitter" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Résoudre" })).toBeNull();
  });

  it("règle en cours : badge « DÉCLENCHÉE » + Acquitter appelle POST /ack", async () => {
    const calls: { url: string; method: string }[] = [];
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      calls.push({ url: String(input), method: init?.method ?? "GET" });
      return new Response(JSON.stringify(makeRule({ acked_at: "2026-05-01T01:00:00Z" })), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }) as typeof fetch;

    render(<AlertsList rules={[makeRule({ last_state: "firing" })]} />, {
      wrapper: wrapper(),
    });
    expect(screen.getByText("DÉCLENCHÉE")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Acquitter" }));

    await waitFor(() => {
      expect(calls.some((c) => c.method === "POST" && c.url.endsWith("/r1/ack"))).toBe(
        true,
      );
    });
  });

  it("règle acquittée : badge « ACQUITTÉE » + Résoudre appelle POST /resolve", async () => {
    const calls: { url: string; method: string }[] = [];
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      calls.push({ url: String(input), method: init?.method ?? "GET" });
      return new Response(JSON.stringify(makeRule({ last_state: "ok" })), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }) as typeof fetch;

    render(
      <AlertsList
        rules={[makeRule({ last_state: "firing", acked_at: "2026-05-01T01:00:00Z" })]}
      />,
      { wrapper: wrapper() },
    );
    expect(screen.getByText("ACQUITTÉE")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Ré-activer" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Résoudre" }));

    await waitFor(() => {
      expect(
        calls.some((c) => c.method === "POST" && c.url.endsWith("/r1/resolve")),
      ).toBe(true);
    });
  });
});

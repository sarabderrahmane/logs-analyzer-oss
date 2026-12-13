import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import {
  QueryClient,
  QueryClientProvider,
} from "@tanstack/react-query";

import { PendingShell } from "./PendingShell";
import type { Session } from "@/lib/api";

const refreshMock = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ refresh: refreshMock, push: vi.fn() }),
}));
vi.mock("@/lib/api", () => ({
  getSession: vi.fn(),
}));

function withProvider(ui: React.ReactNode) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return (
    <QueryClientProvider client={client}>{ui}</QueryClientProvider>
  );
}

const session: Session = {
  id: "abc",
  label: "My Session",
  site_url: "https://example.com",
  status: "processing",
  created_at: "",
  updated_at: "",
  file_name: "logs.gz",
  window_start: null,
  window_end: null,
  total_hits: null,
  googlebot_hits: null,
  ai_bot_hits: null,
  spoofed_hits: null,
  error: null,
};

describe("<PendingShell>", () => {
  beforeEach(() => {
    refreshMock.mockReset();
  });

  it("renders the session label and site URL", () => {
    render(
      withProvider(
        <PendingShell initialSession={session} statusLabel="En cours" />,
      ),
    );
    expect(screen.getByRole("heading", { name: "My Session" })).toBeInTheDocument();
    expect(screen.getByText("https://example.com")).toBeInTheDocument();
  });

  it("displays the initial statusLabel", () => {
    render(
      withProvider(
        <PendingShell initialSession={session} statusLabel="En cours" />,
      ),
    );
    expect(screen.getByText(/En cours/)).toBeInTheDocument();
  });

  it("renders the file name when present", () => {
    render(
      withProvider(
        <PendingShell initialSession={session} statusLabel="En cours" />,
      ),
    );
    expect(screen.getByText(/logs\.gz/)).toBeInTheDocument();
  });

  it("renders an alert when session has an error", () => {
    const failed: Session = {
      ...session,
      status: "failed",
      error: "ingestion crashed",
    };
    render(
      withProvider(
        <PendingShell initialSession={failed} statusLabel="Échec" />,
      ),
    );
    expect(screen.getByRole("alert")).toBeInTheDocument();
    expect(screen.getByText("ingestion crashed")).toBeInTheDocument();
  });
});

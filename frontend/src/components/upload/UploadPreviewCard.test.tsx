/**
 * Phase 5.2 étape 2 — carte de preview avant ingestion.
 */
import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { UploadPreviewCard, type PreviewData } from "./UploadPreviewCard";

const BASE: PreviewData = {
  format: "apache_combined",
  lines_read: 100,
  parsed: 98,
  parse_errors: 2,
  error_rate: 0.02,
  truncated: false,
  sample: [
    {
      ts: "2026-04-10T12:00:00+00:00",
      method: "GET",
      url_path: "/produits/x",
      status: 200,
      response_time_ms: 123,
      user_agent: "Googlebot",
    },
  ],
  window_start: "2026-04-10T12:00:00+00:00",
  window_end: "2026-04-12T09:00:00+00:00",
  timezone_offsets_seen: ["+0200"],
  timezone_naive_lines: 0,
  timezone_assumed: "UTC",
  response_time_unit_detected: "us",
};

function mockPreview(body: unknown, status = 200) {
  globalThis.fetch = vi.fn().mockResolvedValue(
    new Response(JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    }),
  );
}

describe("UploadPreviewCard", () => {
  const originalFetch = globalThis.fetch;
  beforeEach(() => vi.restoreAllMocks());
  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("renders format, quality, timezone and sample", async () => {
    mockPreview(BASE);
    render(
      <UploadPreviewCard file={new File(["x"], "access.log")} />,
    );
    await waitFor(() => {
      expect(screen.getByText("apache_combined")).toBeInTheDocument();
    });
    expect(screen.getByText(/98\/100 lignes/)).toBeInTheDocument();
    expect(screen.getByText(/2026-04-10 → 2026-04-12/)).toBeInTheDocument();
    expect(screen.getByText("+0200")).toBeInTheDocument();
    expect(screen.getByText(/microsecondes/)).toBeInTheDocument();
    expect(screen.getByText("/produits/x")).toBeInTheDocument();
  });

  it("warns loudly on unknown format", async () => {
    mockPreview({ ...BASE, format: "unknown", parsed: 0, error_rate: 1 });
    render(<UploadPreviewCard file={new File(["x"], "weird.log")} />);
    await waitFor(() => {
      expect(screen.getByText("FORMAT NON RECONNU")).toBeInTheDocument();
    });
    expect(screen.getByRole("alert")).toHaveTextContent(/échouera/);
  });

  it("warns when naive lines will get the assumed timezone", async () => {
    mockPreview({
      ...BASE,
      timezone_offsets_seen: [],
      timezone_naive_lines: 100,
    });
    render(<UploadPreviewCard file={new File(["x"], "access.log")} />);
    await waitFor(() => {
      expect(screen.getByText(/100 ligne\(s\) sans fuseau/)).toBeInTheDocument();
    });
    expect(screen.getByText(/assumé UTC/)).toBeInTheDocument();
  });

  it("warns when error rate would block ingestion", async () => {
    mockPreview({ ...BASE, parsed: 80, parse_errors: 20, error_rate: 0.2 });
    render(<UploadPreviewCard file={new File(["x"], "access.log")} />);
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/refusée/);
    });
  });

  it("skips preview for zip archives", async () => {
    const fetchSpy = vi.fn();
    globalThis.fetch = fetchSpy;
    render(<UploadPreviewCard file={new File(["x"], "logs.zip")} />);
    await waitFor(() => {
      expect(screen.getByText(/zip\/rar/)).toBeInTheDocument();
    });
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("shows backend 422 message", async () => {
    mockPreview({ message: "gzip tronqué — envoyer le fichier complet" }, 422);
    render(<UploadPreviewCard file={new File(["x"], "a.log")} />);
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/gzip tronqué/);
    });
  });
});

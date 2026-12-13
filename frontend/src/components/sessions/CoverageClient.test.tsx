/**
 * Phase 6.3 — Tests CoverageClient (complétude temporelle des logs).
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { CoverageClient } from "./CoverageClient";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

function mockCoverage(status: number, body?: unknown) {
  globalThis.fetch = vi.fn().mockResolvedValue(
    new Response(body === undefined ? null : JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    }),
  );
}

const FULL_REPORT = {
  window_start: "2026-04-01",
  window_end: "2026-04-10",
  days_expected: 10,
  days_present: 8,
  day_coverage_pct: 80,
  missing_days: ["2026-04-03", "2026-04-07"],
  missing_days_truncated: false,
  partial_days: [
    { date: "2026-04-05", hours_present: 20, missing_hours: [2, 3, 4, 5] },
  ],
  partial_days_truncated: false,
  duplicate_hits: 0,
  duplicate_pct: 0,
  duplicate_days: [],
  hosts: [],
  hosts_truncated: false,
  arrival_lag: null,
  format_drift: null,
};

describe("CoverageClient", () => {
  const originalFetch = globalThis.fetch;
  beforeEach(() => {
    vi.restoreAllMocks();
  });
  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("affiche KPIs, jours manquants et jours partiels", async () => {
    mockCoverage(200, FULL_REPORT);
    render(<CoverageClient sessionId="s1" />, { wrapper: wrapper() });

    await waitFor(() => {
      expect(screen.getByText("80 %")).toBeInTheDocument();
    });
    expect(screen.getByText("8/10 jours avec hits")).toBeInTheDocument();
    expect(screen.getByText("2026-04-03")).toBeInTheDocument();
    expect(screen.getByText("2026-04-07")).toBeInTheDocument();
    expect(screen.getByText("2026-04-05")).toBeInTheDocument();
    expect(screen.getByText("20/24 h")).toBeInTheDocument();
    expect(
      screen.getByRole("img", { name: /2026-04-05 : heures manquantes 2, 3, 4, 5/ }),
    ).toBeInTheDocument();
  });

  it("couverture complète → message de confiance, pas de sections", async () => {
    mockCoverage(200, {
      ...FULL_REPORT,
      days_present: 10,
      day_coverage_pct: 100,
      missing_days: [],
      partial_days: [],
    });
    render(<CoverageClient sessionId="s1" />, { wrapper: wrapper() });

    await waitFor(() => {
      expect(screen.getByText(/Couverture complète/)).toBeInTheDocument();
    });
    expect(
      screen.queryByRole("region", { name: "Jours sans aucun hit" }),
    ).not.toBeInTheDocument();
  });

  it("409 → session sans hits", async () => {
    mockCoverage(409, { detail: "session has no hits yet" });
    render(<CoverageClient sessionId="s1" />, { wrapper: wrapper() });

    await waitFor(() => {
      expect(
        screen.getByText(/pas encore de hits ingérés/),
      ).toBeInTheDocument();
    });
  });

  it("500 → état indisponible", async () => {
    mockCoverage(500, { detail: "boom" });
    render(<CoverageClient sessionId="s1" />, { wrapper: wrapper() });

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        /Impossible de calculer la couverture/,
      );
    });
  });

  it("affiche la section duplications quand duplicate_hits > 0", async () => {
    mockCoverage(200, {
      ...FULL_REPORT,
      duplicate_hits: 1200,
      duplicate_pct: 5.4,
      duplicate_days: [{ date: "2026-04-04", duplicate_hits: 1200 }],
    });
    render(<CoverageClient sessionId="s1" />, { wrapper: wrapper() });

    await waitFor(() => {
      expect(
        screen.getByRole("region", { name: "Hits dupliqués" }),
      ).toBeInTheDocument();
    });
    expect(screen.getByText(/2026-04-04 · \+1[\s ]200/)).toBeInTheDocument();
  });

  it("masque la section duplications à 0 et affiche les hosts incomplets", async () => {
    mockCoverage(200, {
      ...FULL_REPORT,
      hosts: [
        {
          host: "www.example.com",
          hits: 9000,
          days_present: 10,
          days_expected: 10,
          first_day: "2026-04-01",
          last_day: "2026-04-10",
        },
        {
          host: "shop.example.com",
          hits: 400,
          days_present: 4,
          days_expected: 10,
          first_day: "2026-04-01",
          last_day: "2026-04-10",
        },
      ],
    });
    render(<CoverageClient sessionId="s1" />, { wrapper: wrapper() });

    await waitFor(() => {
      expect(
        screen.getByRole("region", { name: "Couverture par host" }),
      ).toBeInTheDocument();
    });
    expect(
      screen.queryByRole("region", { name: "Hits dupliqués" }),
    ).not.toBeInTheDocument();
    expect(screen.getByText("www.example.com")).toBeInTheDocument();
    expect(screen.getByText("4/10")).toBeInTheDocument();
  });

  it("affiche la section retard d'arrivée quand arrival_lag est présent", async () => {
    mockCoverage(200, {
      ...FULL_REPORT,
      arrival_lag: {
        files_measured: 2,
        median_lag_hours: 25,
        p90_lag_hours: 43.4,
        max_lag_hours: 48,
        late_threshold_hours: 24,
        late_files: 1,
        late_pct: 50,
        most_recent_event: "2026-04-12T00:00:00",
        most_recent_ingest: "2026-04-14T00:00:00",
        files: [
          {
            file_name: "access-b.log",
            window_end: "2026-04-12T00:00:00",
            ingested_at: "2026-04-14T00:00:00",
            lag_hours: 48,
            parsed_hits: 100,
          },
          {
            file_name: "access-a.log",
            window_end: "2026-04-11T00:00:00",
            ingested_at: "2026-04-11T02:00:00",
            lag_hours: 2,
            parsed_hits: 100,
          },
        ],
        files_truncated: false,
      },
    });
    render(<CoverageClient sessionId="s1" />, { wrapper: wrapper() });

    await waitFor(() => {
      expect(
        screen.getByRole("region", { name: "Retard d'arrivée des logs" }),
      ).toBeInTheDocument();
    });
    expect(screen.getByText("access-b.log")).toBeInTheDocument();
    expect(screen.getByText("access-a.log")).toBeInTheDocument();
    // KPIs de retard (labels uniques).
    expect(screen.getByText("Retard médian")).toBeInTheDocument();
    expect(screen.getByText("Fichiers en retard")).toBeInTheDocument();
    // La date compacte apparaît (freshness + ligne fichier).
    expect(screen.getAllByText("2026-04-14 00:00").length).toBeGreaterThanOrEqual(
      1,
    );
  });

  it("masque le retard d'arrivée quand arrival_lag est null", async () => {
    mockCoverage(200, FULL_REPORT);
    render(<CoverageClient sessionId="s1" />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(screen.getByText("80 %")).toBeInTheDocument();
    });
    expect(
      screen.queryByRole("region", { name: "Retard d'arrivée des logs" }),
    ).not.toBeInTheDocument();
  });

  it("affiche la dérive de format (plusieurs formats + rejets)", async () => {
    mockCoverage(200, {
      ...FULL_REPORT,
      format_drift: {
        formats: [
          {
            detected_format: "combined",
            files: 3,
            parsed_hits: 3000,
            first_ingest: "2026-04-01T00:00:00",
            last_ingest: "2026-04-05T00:00:00",
          },
          {
            detected_format: "json",
            files: 1,
            parsed_hits: 700,
            first_ingest: "2026-04-06T00:00:00",
            last_ingest: "2026-04-06T00:00:00",
          },
        ],
        multiple_formats: true,
        rejection_threshold_pct: 5,
        high_rejection_files: [
          {
            file_name: "b.log",
            detected_format: "json",
            rejected_lines: 300,
            total_lines: 1000,
            rejected_pct: 30,
            ingested_at: "2026-04-06T00:00:00",
          },
        ],
        overall_rejected_pct: 7.5,
        files_measured: 4,
      },
    });
    render(<CoverageClient sessionId="s1" />, { wrapper: wrapper() });

    await waitFor(() => {
      expect(
        screen.getByRole("region", { name: "Dérive de format" }),
      ).toBeInTheDocument();
    });
    expect(screen.getByText("2 formats détectés")).toBeInTheDocument();
    expect(screen.getByText("b.log")).toBeInTheDocument();
    expect(screen.getByText("30 %")).toBeInTheDocument();
  });

  it("masque la dérive de format quand un seul format propre", async () => {
    mockCoverage(200, {
      ...FULL_REPORT,
      format_drift: {
        formats: [
          {
            detected_format: "combined",
            files: 2,
            parsed_hits: 2000,
            first_ingest: "2026-04-01T00:00:00",
            last_ingest: "2026-04-05T00:00:00",
          },
        ],
        multiple_formats: false,
        rejection_threshold_pct: 5,
        high_rejection_files: [],
        overall_rejected_pct: 0.1,
        files_measured: 2,
      },
    });
    render(<CoverageClient sessionId="s1" />, { wrapper: wrapper() });
    await waitFor(() => {
      expect(screen.getByText("80 %")).toBeInTheDocument();
    });
    expect(
      screen.queryByRole("region", { name: "Dérive de format" }),
    ).not.toBeInTheDocument();
  });

  it("signale les listes tronquées", async () => {
    mockCoverage(200, {
      ...FULL_REPORT,
      missing_days_truncated: true,
      partial_days_truncated: true,
    });
    render(<CoverageClient sessionId="s1" />, { wrapper: wrapper() });

    await waitFor(() => {
      expect(screen.getByText("2+")).toBeInTheDocument();
    });
    expect(screen.getByText("1+")).toBeInTheDocument();
    expect(screen.getAllByText(/liste plafonnée à 100/)).toHaveLength(2);
  });
});

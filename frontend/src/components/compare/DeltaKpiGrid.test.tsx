/**
 * T-F-49 — Tests DeltaKpiGrid (logic d'inversion polarité).
 */
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { DeltaKpiGrid } from "./DeltaKpiGrid";

describe("DeltaKpiGrid", () => {
  it("renders empty message when no overlapping kpi", () => {
    render(
      <DeltaKpiGrid
        a={{ session_id: "a", label: "A", kpis: { custom: 1 } }}
        b={{ session_id: "b", label: "B", kpis: { custom: 2 } }}
        deltas={{}}
      />,
    );
    expect(
      screen.getByText(/Pas de KPIs comparables/),
    ).toBeInTheDocument();
  });

  it("renders kpi rows with values and delta", () => {
    render(
      <DeltaKpiGrid
        a={{ session_id: "a", label: "A", kpis: { total_hits: 1000 } }}
        b={{ session_id: "b", label: "B", kpis: { total_hits: 1500 } }}
        deltas={{
          total_hits: { absolute: 500, percent: 50, direction: "up" },
        }}
      />,
    );
    expect(screen.getByText(/Hits totaux/)).toBeInTheDocument();
    expect(screen.getByText(/\+50\.0%/)).toBeInTheDocument();
  });

  it("colors negative-polarity kpis red when direction=up", () => {
    const { container } = render(
      <DeltaKpiGrid
        a={{ session_id: "a", label: "A", kpis: { spoofed_hits: 10 } }}
        b={{ session_id: "b", label: "B", kpis: { spoofed_hits: 50 } }}
        deltas={{
          spoofed_hits: { absolute: 40, percent: 400, direction: "up" },
        }}
      />,
    );
    expect(container.innerHTML).toContain("text-red");
  });
});

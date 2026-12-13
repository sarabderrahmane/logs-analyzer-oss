/**
 * T-F-40 — Tests StackedAreaTimeline.
 */
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { StackedAreaTimeline } from "./StackedAreaTimeline";

const points = Array.from({ length: 7 }, (_, i) => ({
  day: `2026-04-0${i + 1}`,
  values: { googlebot: 100 + i * 10, gptbot: 30 + i * 5, bingbot: 10 + i },
}));

const series = [
  { key: "googlebot", label: "Googlebot" },
  { key: "gptbot", label: "GPTBot" },
  { key: "bingbot", label: "Bingbot" },
];

describe("StackedAreaTimeline", () => {
  it("renders series legend", () => {
    render(
      <StackedAreaTimeline
        width={500}
        height={300}
        points={points}
        series={series}
      />,
    );
    expect(screen.getByText("Googlebot")).toBeInTheDocument();
    expect(screen.getByText("GPTBot")).toBeInTheDocument();
    expect(screen.getByText("Bingbot")).toBeInTheDocument();
  });

  it("renders empty state with no points", () => {
    render(
      <StackedAreaTimeline width={500} height={300} points={[]} series={series} />,
    );
    expect(screen.getByText(/Pas de données/)).toBeInTheDocument();
  });

  it("toggles series visibility on legend click", () => {
    const { container } = render(
      <StackedAreaTimeline
        width={500}
        height={300}
        points={points}
        series={series}
      />,
    );
    // Legend buttons (aria-pressed)
    const legendButtons = container.querySelectorAll('g[role="button"]');
    expect(legendButtons.length).toBe(3);
    // Click first → should now have aria-pressed=false
    fireEvent.click(legendButtons[0]!);
    expect(legendButtons[0]!.getAttribute("aria-pressed")).toBe("false");
    // Click again → re-enable
    fireEvent.click(legendButtons[0]!);
    expect(legendButtons[0]!.getAttribute("aria-pressed")).toBe("true");
  });
});

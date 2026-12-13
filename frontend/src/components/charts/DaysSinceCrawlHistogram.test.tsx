import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";

import { DaysSinceCrawlHistogram } from "./DaysSinceCrawlHistogram";

const baseBuckets = [
  { label: "Aujourd'hui", count: 100, danger: false },
  { label: "1-7 jours", count: 50, danger: false },
  { label: "8-30 jours", count: 30, danger: false },
  { label: "31-60 jours", count: 20, danger: false },
  { label: "61-130 jours", count: 10, danger: false },
  { label: ">130 jours", count: 5, danger: true },
];

describe("<DaysSinceCrawlHistogram>", () => {
  it("renders all buckets with labels", () => {
    render(
      <DaysSinceCrawlHistogram
        buckets={baseBuckets}
        total={215}
        animate={false}
      />,
    );
    for (const b of baseBuckets) {
      expect(screen.getByText(b.label)).toBeInTheDocument();
    }
  });

  it("displays alert when danger bucket has URLs", () => {
    render(
      <DaysSinceCrawlHistogram
        buckets={baseBuckets}
        total={215}
        desindexationLink="/sessions/xyz/neglected/desindexation-risk"
        animate={false}
      />,
    );
    const alert = screen.getByRole("alert");
    expect(alert).toBeInTheDocument();
    expect(alert).toHaveTextContent("Règle des 130 jours");
    expect(
      screen.getByRole("link", { name: /voir la liste/i }),
    ).toHaveAttribute("href", "/sessions/xyz/neglected/desindexation-risk");
  });

  it("hides alert when danger bucket is empty", () => {
    const noDanger = baseBuckets.map((b) =>
      b.danger ? { ...b, count: 0 } : b,
    );
    render(
      <DaysSinceCrawlHistogram
        buckets={noDanger}
        total={210}
        animate={false}
      />,
    );
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("renders friendly empty state when total = 0", () => {
    render(
      <DaysSinceCrawlHistogram
        buckets={baseBuckets.map((b) => ({ ...b, count: 0 }))}
        total={0}
        animate={false}
      />,
    );
    expect(screen.getByRole("status")).toHaveTextContent(/Pas encore/);
  });

  it("computes total percentage per bucket", () => {
    render(
      <DaysSinceCrawlHistogram
        buckets={baseBuckets}
        total={200}
        animate={false}
      />,
    );
    // 100 / 200 = 50.0%
    expect(screen.getByText("50.0%")).toBeInTheDocument();
  });
});

/**
 * T-F-36 — Tests CrawlHeatmap.
 */
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { HeatmapRow } from "@/hooks/queries/useCrawlHeatmap";

import { CrawlHeatmap } from "./CrawlHeatmap";

function makeData(): { days: string[]; rows: HeatmapRow[]; max: number } {
  const days = ["2026-04-01", "2026-04-02", "2026-04-03"];
  const rows: HeatmapRow[] = [
    { key: "/a", label: "/page-a", values: [10, 20, 5] },
    { key: "/b", label: "/page-b", values: [3, 0, 12] },
  ];
  return { days, rows, max: 20 };
}

describe("CrawlHeatmap", () => {
  it("renders rows and days labels", () => {
    const { days, rows, max } = makeData();
    render(
      <CrawlHeatmap
        width={500}
        height={200}
        days={days}
        rows={rows}
        max={max}
      />,
    );
    expect(screen.getAllByText("/page-a").length).toBeGreaterThan(0);
    expect(screen.getAllByText("/page-b").length).toBeGreaterThan(0);
    // a11y caption
    expect(screen.getByText(/Heatmap URL/)).toBeInTheDocument();
  });

  it("renders empty state when no data", () => {
    render(<CrawlHeatmap width={400} height={200} days={[]} rows={[]} max={0} />);
    expect(screen.getByText(/Pas de données heatmap/)).toBeInTheDocument();
  });

  it("calls onCellClick with row + day + value", () => {
    const { days, rows, max } = makeData();
    const onCellClick = vi.fn();
    const { container } = render(
      <CrawlHeatmap
        width={500}
        height={200}
        days={days}
        rows={rows}
        max={max}
        onCellClick={onCellClick}
      />,
    );
    const rects = container.querySelectorAll("rect");
    expect(rects.length).toBeGreaterThan(0);
    fireEvent.click(rects[0]!);
    expect(onCellClick).toHaveBeenCalledTimes(1);
    expect(onCellClick.mock.calls[0]![0].key).toBe("/a");
    expect(onCellClick.mock.calls[0]![1]).toBe("2026-04-01");
    expect(onCellClick.mock.calls[0]![2]).toBe(10);
  });

  it("renders sr-only data table for a11y", () => {
    const { days, rows, max } = makeData();
    const { container } = render(
      <CrawlHeatmap width={500} height={200} days={days} rows={rows} max={max} />,
    );
    const table = container.querySelector("table");
    expect(table).toBeTruthy();
    expect(table?.classList.contains("sr-only")).toBe(true);
  });
});

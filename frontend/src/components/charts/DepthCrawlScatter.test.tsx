/**
 * T-F-38 — Tests DepthCrawlScatter.
 */
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { DepthCrawlScatter } from "./DepthCrawlScatter";

const points = [
  { url: "/a", depth: 1, hits: 100, template: "/produit", pagerank: 0.4 },
  { url: "/b", depth: 2, hits: 50, template: "/produit", pagerank: 0.2 },
  { url: "/c", depth: 3, hits: 10, template: "/categorie" },
  { url: "/d", depth: 0, hits: 500, template: "/home" },
];

describe("DepthCrawlScatter", () => {
  it("renders one circle per point", () => {
    const { container } = render(
      <DepthCrawlScatter width={500} height={300} points={points} />,
    );
    expect(container.querySelectorAll("circle").length).toBeGreaterThanOrEqual(
      points.length,
    );
  });

  it("renders empty state with no points", () => {
    render(<DepthCrawlScatter width={500} height={300} points={[]} />);
    expect(screen.getByText(/Pas de points/)).toBeInTheDocument();
  });

  it("calls onPointClick on circle click", () => {
    const onClick = vi.fn();
    const { container } = render(
      <DepthCrawlScatter
        width={500}
        height={300}
        points={points}
        onPointClick={onClick}
      />,
    );
    const allCircles = container.querySelectorAll("circle");
    // first circles = points (legend circles come after) — click first
    fireEvent.click(allCircles[0]!);
    expect(onClick).toHaveBeenCalled();
  });
});

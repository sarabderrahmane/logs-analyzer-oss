/**
 * T-F-39 — Tests TemplateTreemap.
 */
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { TemplateTreemap } from "./TemplateTreemap";

const data = [
  { template: "/produit/{slug}", hits: 4500, waste: 0.1 },
  { template: "/categorie/{slug}", hits: 1200, waste: 0.6 },
  { template: "/blog/{year}/{slug}", hits: 800, waste: 0.0 },
  { template: "/search?q=*", hits: 300, waste: 0.95 },
];

describe("TemplateTreemap", () => {
  it("renders sr-only data table for a11y", () => {
    const { container } = render(
      <TemplateTreemap width={600} height={400} data={data} />,
    );
    const table = container.querySelector("table");
    expect(table?.classList.contains("sr-only")).toBe(true);
    expect(table?.textContent).toContain("/produit/{slug}");
  });

  it("renders empty state when no data", () => {
    render(<TemplateTreemap width={400} height={300} data={[]} />);
    expect(screen.getByText(/Pas de templates/)).toBeInTheDocument();
  });

  it("calls onTemplateClick when a tile is clicked", () => {
    const onClick = vi.fn();
    const { container } = render(
      <TemplateTreemap
        width={600}
        height={400}
        data={data}
        onTemplateClick={onClick}
      />,
    );
    // Click on a rect (leaf) — the click handler is on the parent <g>
    const rects = container.querySelectorAll("svg rect");
    expect(rects.length).toBeGreaterThan(0);
    // bubbles: click on rect → propagates to parent <g> with onClick
    fireEvent.click(rects[0]!);
    expect(onClick).toHaveBeenCalled();
  });
});

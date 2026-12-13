/**
 * T-F-37 — Tests CrawlSankey.
 */
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { CrawlSankey } from "./CrawlSankey";

const data = [
  { status: 200, template: "/produit", bot: "googlebot", count: 500 },
  { status: 200, template: "/categorie", bot: "googlebot", count: 200 },
  { status: 301, template: "/categorie", bot: "googlebot", count: 50 },
  { status: 404, template: "/legacy", bot: "bingbot", count: 30 },
  { status: 200, template: "/blog", bot: "gptbot", count: 80 },
];

describe("CrawlSankey", () => {
  it("renders nodes and links", () => {
    const { container } = render(
      <CrawlSankey width={600} height={400} data={data} />,
    );
    // We expect <rect> nodes for each unique node and <path> for each link
    expect(container.querySelectorAll("rect").length).toBeGreaterThan(0);
    expect(container.querySelectorAll("path").length).toBeGreaterThan(0);
  });

  it("renders empty state with no data", () => {
    render(<CrawlSankey width={400} height={300} data={[]} />);
    expect(screen.getByText(/Pas de données Sankey/)).toBeInTheDocument();
  });

  it("renders sr-only data table", () => {
    const { container } = render(
      <CrawlSankey width={600} height={400} data={data} />,
    );
    const table = container.querySelector("table");
    expect(table?.classList.contains("sr-only")).toBe(true);
  });

  it("buckets templates beyond max into Other", () => {
    const many = Array.from({ length: 15 }, (_, i) => ({
      status: 200,
      template: `/t${i}`,
      bot: "googlebot",
      count: 100 - i,
    }));
    const { container } = render(
      <CrawlSankey width={800} height={500} data={many} maxTemplates={5} />,
    );
    // Should have a node labelled "Other"
    const labels = Array.from(container.querySelectorAll("text")).map((t) => t.textContent);
    expect(labels).toContain("Other");
  });
});

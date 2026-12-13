import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { CrawlRatioByTemplate } from "./CrawlRatioByTemplate";

const baseRows = [
  {
    template: "/produit/",
    total_urls_known: 1000,
    urls_crawled: 850,
    ratio_crawled: 0.85,
    hits_googlebot: 12000,
  },
  {
    template: "/blog/",
    total_urls_known: 200,
    urls_crawled: 30,
    ratio_crawled: 0.15,
    hits_googlebot: 80,
  },
  {
    template: "/categorie/",
    total_urls_known: 500,
    urls_crawled: 250,
    ratio_crawled: 0.5,
    hits_googlebot: 1500,
  },
];

describe("<CrawlRatioByTemplate>", () => {
  it("renders all templates", () => {
    render(<CrawlRatioByTemplate rows={baseRows} animate={false} />);
    expect(screen.getByText("/produit/")).toBeInTheDocument();
    expect(screen.getByText("/blog/")).toBeInTheDocument();
    expect(screen.getByText("/categorie/")).toBeInTheDocument();
  });

  it("sorts worst (lowest ratio) to top", () => {
    const { container } = render(
      <CrawlRatioByTemplate rows={baseRows} animate={false} />,
    );
    const labels = container.querySelectorAll("tbody tr [title]");
    expect(labels[0]?.getAttribute("title")).toBe("/blog/");
    expect(labels[1]?.getAttribute("title")).toBe("/categorie/");
    expect(labels[2]?.getAttribute("title")).toBe("/produit/");
  });

  it("calls onTemplateClick when row clicked", async () => {
    const user = userEvent.setup();
    const onTemplateClick = vi.fn();
    render(
      <CrawlRatioByTemplate
        rows={baseRows}
        animate={false}
        onTemplateClick={onTemplateClick}
      />,
    );
    const buttons = screen.getAllByRole("button");
    await user.click(buttons[0]!);
    expect(onTemplateClick).toHaveBeenCalledWith("/blog/");
  });

  it("renders friendly empty state", () => {
    render(<CrawlRatioByTemplate rows={[]} animate={false} />);
    expect(screen.getByRole("status")).toHaveTextContent(/Pas encore/);
  });
});

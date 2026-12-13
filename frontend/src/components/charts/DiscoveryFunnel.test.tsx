import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { DiscoveryFunnel } from "./DiscoveryFunnel";

const stages = [
  { name: "in_sitemap", count: 12000, dropoff_pct_from_previous: null },
  {
    name: "crawled_by_googlebot",
    count: 9500,
    dropoff_pct_from_previous: 20.83,
  },
  { name: "indexable", count: 8800, dropoff_pct_from_previous: 7.37 },
  { name: "responded_2xx", count: 8500, dropoff_pct_from_previous: 3.41 },
  { name: "active_seo", count: 4200, dropoff_pct_from_previous: 50.59 },
];

describe("<DiscoveryFunnel>", () => {
  it("renders all stages with labels", () => {
    render(<DiscoveryFunnel stages={stages} />);
    expect(screen.getByText(/Dans sitemap/i)).toBeInTheDocument();
    expect(screen.getByText(/Crawlées Googlebot/i)).toBeInTheDocument();
    expect(screen.getByText(/Actives \(referer SEO\)/i)).toBeInTheDocument();
  });

  it("displays dropoff percentages", () => {
    render(<DiscoveryFunnel stages={stages} />);
    expect(screen.getByText(/-20\.8/i)).toBeInTheDocument();
    expect(screen.getByText(/-50\.6/i)).toBeInTheDocument();
  });

  it("calls onStageClick when stage clicked", async () => {
    const user = userEvent.setup();
    const onStageClick = vi.fn();
    render(<DiscoveryFunnel stages={stages} onStageClick={onStageClick} />);
    const buttons = screen.getAllByRole("button");
    await user.click(buttons[0]!);
    expect(onStageClick).toHaveBeenCalledWith("in_sitemap");
  });

  it("renders warning slot when provided", () => {
    render(
      <DiscoveryFunnel
        stages={stages}
        warning="Sitemap non importé — étape 1 indisponible."
      />,
    );
    expect(screen.getByRole("note")).toHaveTextContent(/Sitemap non importé/);
  });

  it("renders friendly empty state", () => {
    render(<DiscoveryFunnel stages={[]} />);
    expect(screen.getByRole("status")).toHaveTextContent(/Pas encore/);
  });
});

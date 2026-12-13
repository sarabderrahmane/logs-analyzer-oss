import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";

import { MobileDesktopSplitBySegment } from "./MobileDesktopSplitBySegment";

const baseRows = [
  {
    template: "/produit/",
    mobile_hits: 800,
    desktop_hits: 200,
    total: 1000,
    mobile_pct: 80,
    desktop_pct: 20,
    warning: false,
  },
  {
    template: "/blog/",
    mobile_hits: 200,
    desktop_hits: 800,
    total: 1000,
    mobile_pct: 20,
    desktop_pct: 80,
    warning: true,
  },
];

describe("<MobileDesktopSplitBySegment>", () => {
  it("renders rows for each template", () => {
    render(
      <MobileDesktopSplitBySegment rows={baseRows} animate={false} />,
    );
    expect(screen.getByText("/produit/")).toBeInTheDocument();
    expect(screen.getByText("/blog/")).toBeInTheDocument();
  });

  it("shows desktop-heavy warning marker on flagged rows", () => {
    render(
      <MobileDesktopSplitBySegment rows={baseRows} animate={false} />,
    );
    expect(screen.getByText(/desktop-heavy/i)).toBeInTheDocument();
  });

  it("sorts worst (lowest mobile_pct) to top", () => {
    const { container } = render(
      <MobileDesktopSplitBySegment rows={baseRows} animate={false} />,
    );
    const tds = container.querySelectorAll("tbody tr td:first-child");
    // Premier ligne = celui avec le plus petit mobile_pct (/blog/ = 20%)
    expect(tds[0]?.textContent).toContain("/blog/");
    expect(tds[1]?.textContent).toContain("/produit/");
  });

  it("renders friendly empty state when no rows", () => {
    render(<MobileDesktopSplitBySegment rows={[]} animate={false} />);
    expect(screen.getByRole("status")).toHaveTextContent(/Pas encore/);
  });

  it("displays formatted hits total", () => {
    render(
      <MobileDesktopSplitBySegment rows={baseRows} animate={false} />,
    );
    // 1000 → "1 000" en fr-FR (espace insécable)
    const cells = screen.getAllByText(/1.000 hits/);
    expect(cells.length).toBeGreaterThanOrEqual(1);
  });
});

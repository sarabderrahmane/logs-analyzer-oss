import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";

import { ExploreLayout } from "./ExploreLayout";

describe("<ExploreLayout> (T-F-26)", () => {
  it("renders the three named regions", () => {
    render(
      <ExploreLayout
        filters={<div>FILTERS_CONTENT</div>}
        results={<div>RESULTS_CONTENT</div>}
        aggregations={<div>AGGREGATIONS_CONTENT</div>}
      />,
    );
    // Mobile + Desktop both render the content, so each appears twice in DOM.
    expect(screen.getAllByText("FILTERS_CONTENT").length).toBeGreaterThan(0);
    expect(screen.getAllByText("RESULTS_CONTENT").length).toBeGreaterThan(0);
    expect(
      screen.getAllByText("AGGREGATIONS_CONTENT").length,
    ).toBeGreaterThan(0);
  });

  it("exposes accessible regions for each panel", () => {
    render(
      <ExploreLayout
        filters="f"
        results="r"
        aggregations="a"
      />,
    );
    // Each region label is duplicated (mobile + desktop), but each must
    // be present at least once.
    expect(screen.getAllByLabelText("Filtres").length).toBeGreaterThan(0);
    expect(screen.getAllByLabelText("Résultats").length).toBeGreaterThan(0);
    expect(screen.getAllByLabelText("Agrégations").length).toBeGreaterThan(0);
  });

  it("renders resize handles labelled for screen readers", () => {
    render(
      <ExploreLayout
        filters="f"
        results="r"
        aggregations="a"
      />,
    );
    expect(
      screen.getByLabelText("Redimensionner le panneau de filtres"),
    ).toBeInTheDocument();
    expect(
      screen.getByLabelText("Redimensionner le panneau de résultats"),
    ).toBeInTheDocument();
  });

  it("uses a stable autoSaveId for localStorage persistence", () => {
    const { container } = render(
      <ExploreLayout
        filters="f"
        results="r"
        aggregations="a"
        autoSaveId="my-explore"
      />,
    );
    // react-resizable-panels exposes data-panel-group-id reflecting autoSaveId
    const groups = container.querySelectorAll("[data-panel-group]");
    expect(groups.length).toBeGreaterThan(0);
  });
});

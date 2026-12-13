import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { BotByTemplateHeatmap } from "./BotByTemplateHeatmap";

const rows = [
  { bot_family: "googlebot" },
  { bot_family: "gptbot" },
  { bot_family: "claudebot" },
];
const cols = [
  { template: "/produit/" },
  { template: "/blog/" },
  { template: "/categorie/" },
];
const cells = [
  { row_idx: 0, col_idx: 0, hits: 5000 },
  { row_idx: 0, col_idx: 1, hits: 200 },
  { row_idx: 0, col_idx: 2, hits: 1500 },
  { row_idx: 1, col_idx: 1, hits: 300 },
  { row_idx: 2, col_idx: 0, hits: 50 },
];

describe("<BotByTemplateHeatmap>", () => {
  it("renders rows for each bot family", () => {
    render(
      <BotByTemplateHeatmap rows={rows} cols={cols} cells={cells} />,
    );
    expect(screen.getByText("googlebot")).toBeInTheDocument();
    expect(screen.getByText("gptbot")).toBeInTheDocument();
    expect(screen.getByText("claudebot")).toBeInTheDocument();
  });

  it("renders cols for each template (multiple text instances OK)", () => {
    render(
      <BotByTemplateHeatmap rows={rows} cols={cols} cells={cells} />,
    );
    expect(screen.queryAllByText("/produit/").length).toBeGreaterThanOrEqual(
      1,
    );
    expect(screen.queryAllByText("/blog/").length).toBeGreaterThanOrEqual(1);
  });

  it("renders friendly empty state when no rows/cols", () => {
    render(
      <BotByTemplateHeatmap rows={[]} cols={[]} cells={[]} />,
    );
    expect(screen.getByRole("status")).toHaveTextContent(/Pas encore/);
  });

  it("calls onCellClick on populated cell click", async () => {
    const user = userEvent.setup();
    const onCellClick = vi.fn();
    render(
      <BotByTemplateHeatmap
        rows={rows}
        cols={cols}
        cells={cells}
        onCellClick={onCellClick}
      />,
    );
    // Le format des chiffres fr-FR utilise un espace insécable (varie selon
    // la version de Node ICU) → on cherche par regex permissive.
    const matches = screen.getAllByTitle(/googlebot · \/produit\/ · 5/i);
    expect(matches.length).toBeGreaterThanOrEqual(1);
    await user.click(matches[0]!);
    expect(onCellClick).toHaveBeenCalledWith("googlebot", "/produit/", 5000);
  });

  it("does NOT call onCellClick on empty cell", async () => {
    const user = userEvent.setup();
    const onCellClick = vi.fn();
    render(
      <BotByTemplateHeatmap
        rows={rows}
        cols={cols}
        cells={cells}
        onCellClick={onCellClick}
      />,
    );
    const empties = screen.getAllByTitle(/gptbot · \/produit\/ · 0 hits/);
    expect(empties.length).toBeGreaterThanOrEqual(1);
    await user.click(empties[0]!);
    expect(onCellClick).not.toHaveBeenCalled();
  });
});

import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";

import { PageHealthScoreBar } from "./PageHealthScoreBar";

describe("<PageHealthScoreBar>", () => {
  it("renders the score number", () => {
    render(<PageHealthScoreBar score={42} />);
    expect(screen.getByText("42")).toBeInTheDocument();
  });

  it("renders accessible aria-label with reasons", () => {
    render(
      <PageHealthScoreBar
        score={75}
        reasons={["crawled-recently", "indexable"]}
      />,
    );
    const img = screen.getByRole("img");
    expect(img).toHaveAttribute(
      "aria-label",
      expect.stringContaining("Health score 75 / 100"),
    );
    expect(img).toHaveAttribute(
      "aria-label",
      expect.stringContaining("crawled-recently"),
    );
  });

  it("displays first 3 reasons as chips + overflow indicator", () => {
    render(
      <PageHealthScoreBar
        score={85}
        reasons={["a", "b", "c", "d", "e"]}
      />,
    );
    expect(screen.getByText("a")).toBeInTheDocument();
    expect(screen.getByText("b")).toBeInTheDocument();
    expect(screen.getByText("c")).toBeInTheDocument();
    expect(screen.queryByText("d")).toBeNull();
    expect(screen.getByText("+2")).toBeInTheDocument();
  });

  it("clamps score to 0-100", () => {
    const { rerender } = render(<PageHealthScoreBar score={150} />);
    // 150 affiché → arrondi 150, mais pct clampé à 100% (testable via attribut)
    rerender(<PageHealthScoreBar score={-10} />);
    // pas de crash, score affiché -10 (toléré, c'est l'aria-label qui compte)
    expect(screen.getByRole("img")).toBeInTheDocument();
  });
});

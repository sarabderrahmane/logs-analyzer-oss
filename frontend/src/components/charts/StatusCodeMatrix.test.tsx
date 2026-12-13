import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { StatusCodeMatrix } from "./StatusCodeMatrix";

const days = ["2026-04-28", "2026-04-29", "2026-04-30"];
const codes = ["200", "301", "404", "500"];
const cells = [
  { day: "2026-04-28", code: "200", count: 1200 },
  { day: "2026-04-28", code: "404", count: 12 },
  { day: "2026-04-29", code: "200", count: 1500 },
  { day: "2026-04-29", code: "500", count: 80 },
  { day: "2026-04-30", code: "200", count: 1100 },
  { day: "2026-04-30", code: "404", count: 5 },
];

describe("<StatusCodeMatrix>", () => {
  it("renders header row with all codes", () => {
    render(<StatusCodeMatrix days={days} codes={codes} cells={cells} />);
    for (const c of codes) {
      // Code peut apparaître plusieurs fois (header + sr-only) → utiliser
      // queryAllByText et vérifier au moins 1 occurrence
      expect(screen.queryAllByText(c).length).toBeGreaterThanOrEqual(1);
    }
  });

  it("renders one row per day with formatted MM-DD", () => {
    render(<StatusCodeMatrix days={days} codes={codes} cells={cells} />);
    expect(screen.getByText("04-28")).toBeInTheDocument();
    expect(screen.getByText("04-29")).toBeInTheDocument();
    expect(screen.getByText("04-30")).toBeInTheDocument();
  });

  it("renders friendly empty state when no data", () => {
    render(<StatusCodeMatrix days={[]} codes={[]} cells={[]} />);
    expect(screen.getByRole("status")).toHaveTextContent(/Pas encore/);
  });

  it("calls onCellClick on cell click", async () => {
    const user = userEvent.setup();
    const onCellClick = vi.fn();
    render(
      <StatusCodeMatrix
        days={days}
        codes={codes}
        cells={cells}
        onCellClick={onCellClick}
      />,
    );
    // Sélectionne la cellule via title
    const cell = screen.getByTitle("2026-04-29 · 500 · 80 hits");
    await user.click(cell);
    expect(onCellClick).toHaveBeenCalledWith("2026-04-29", "500", 80);
  });

  it("does NOT call onCellClick on empty cell", async () => {
    const user = userEvent.setup();
    const onCellClick = vi.fn();
    render(
      <StatusCodeMatrix
        days={days}
        codes={codes}
        cells={cells}
        onCellClick={onCellClick}
      />,
    );
    // Cell 04-28 / 500 = 0 hits
    const cell = screen.getByTitle("2026-04-28 · 500 · 0 hits");
    await user.click(cell);
    expect(onCellClick).not.toHaveBeenCalled();
  });
});

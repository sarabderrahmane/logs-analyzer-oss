import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";

import { Tooltip } from "./Tooltip";

describe("<Tooltip>", () => {
  it("renders the trigger child", () => {
    render(
      <Tooltip content="info">
        <button>trigger</button>
      </Tooltip>,
    );
    expect(
      screen.getByRole("button", { name: "trigger" }),
    ).toBeInTheDocument();
  });

  it("does not render content until interaction", () => {
    render(
      <Tooltip content="hidden info">
        <button>trigger</button>
      </Tooltip>,
    );
    // Radix renders the tooltip content lazily (inside a portal on hover/focus).
    // Without interaction it should not be in the DOM.
    expect(screen.queryByText("hidden info")).toBeNull();
  });
});

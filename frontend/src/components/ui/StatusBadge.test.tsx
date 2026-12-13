import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";

import { StatusBadge } from "./StatusBadge";

describe("<StatusBadge>", () => {
  it("renders children as text", () => {
    render(<StatusBadge>Analysée</StatusBadge>);
    expect(screen.getByText("Analysée")).toBeInTheDocument();
  });

  it("applies tone-specific classes", () => {
    const { rerender } = render(
      <StatusBadge tone="success">OK</StatusBadge>,
    );
    expect(screen.getByText("OK").className).toMatch(/emerald/);

    rerender(<StatusBadge tone="danger">KO</StatusBadge>);
    expect(screen.getByText("KO").className).toMatch(/red/);
  });

  it("renders a dot when dot=true", () => {
    const { container } = render(
      <StatusBadge tone="info" dot>
        live
      </StatusBadge>,
    );
    // The dot is an aria-hidden span sibling of the text node.
    const dots = container.querySelectorAll("[aria-hidden]");
    expect(dots.length).toBeGreaterThan(0);
  });

  it("does not render a dot when dot is omitted", () => {
    const { container } = render(<StatusBadge>plain</StatusBadge>);
    expect(container.querySelectorAll("[aria-hidden]").length).toBe(0);
  });

  it("merges custom className", () => {
    render(
      <StatusBadge className="my-custom-class" tone="warning">
        warn
      </StatusBadge>,
    );
    expect(screen.getByText("warn").className).toMatch(/my-custom-class/);
  });
});

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";

import { Eyebrow } from "./Eyebrow";

describe("<Eyebrow>", () => {
  it("renders children", () => {
    render(<Eyebrow>Section</Eyebrow>);
    expect(screen.getByText("Section")).toBeInTheDocument();
  });

  it("renders a dot when withDot=true", () => {
    const { container } = render(<Eyebrow withDot>Live</Eyebrow>);
    expect(container.querySelectorAll("[aria-hidden]").length).toBeGreaterThan(
      0,
    );
  });

  it("applies tone classes", () => {
    render(<Eyebrow tone="warning">warn</Eyebrow>);
    expect(screen.getByText("warn").className).toMatch(/amber/);
  });
});

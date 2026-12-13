import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";

import { KpiCard } from "./KpiCard";

describe("<KpiCard>", () => {
  it("renders label and value", () => {
    render(<KpiCard label="Hits" value="1 234" />);
    expect(screen.getByText("Hits")).toBeInTheDocument();
    expect(screen.getByText("1 234")).toBeInTheDocument();
  });

  it("renders sublabel when provided", () => {
    render(
      <KpiCard label="Crawl" value="50%" sublabel="du trafic" />,
    );
    expect(screen.getByText("du trafic")).toBeInTheDocument();
  });

  it("renders a positive delta with leading +", () => {
    render(<KpiCard label="Up" value="10" delta={5} />);
    expect(screen.getByText("+5")).toBeInTheDocument();
  });

  it("renders a negative delta as-is (- prefix from number)", () => {
    render(<KpiCard label="Down" value="10" delta={-3} />);
    expect(screen.getByText("-3")).toBeInTheDocument();
  });

  it("renders trailing slot (eg. sparkline)", () => {
    render(
      <KpiCard
        label="Foo"
        value={42}
        trailing={<span data-testid="spark">spark</span>}
      />,
    );
    expect(screen.getByTestId("spark")).toBeInTheDocument();
  });

  it("renders a 0 value (does not coerce to falsy)", () => {
    render(<KpiCard label="Zero" value={0} />);
    expect(screen.getByText("0")).toBeInTheDocument();
  });
});

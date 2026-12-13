import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";

import { AccentLine, SectionCard } from "./SectionCard";

describe("<SectionCard>", () => {
  it("renders children and title", () => {
    render(
      <SectionCard title="My title">
        <p>body</p>
      </SectionCard>,
    );
    expect(
      screen.getByRole("heading", { level: 2, name: "My title" }),
    ).toBeInTheDocument();
    expect(screen.getByText("body")).toBeInTheDocument();
  });

  it("renders eyebrow + description when provided", () => {
    render(
      <SectionCard
        title="t"
        eyebrow="Section 01"
        description="ipsum lorem"
      >
        body
      </SectionCard>,
    );
    expect(screen.getByText("Section 01")).toBeInTheDocument();
    expect(screen.getByText("ipsum lorem")).toBeInTheDocument();
  });

  it("renders the action slot at the right", () => {
    render(
      <SectionCard title="t" action={<button>do</button>}>
        x
      </SectionCard>,
    );
    expect(screen.getByRole("button", { name: "do" })).toBeInTheDocument();
  });

  it("respects `as` for the wrapping element", () => {
    const { container } = render(
      <SectionCard as="aside" title="t">
        x
      </SectionCard>,
    );
    expect(container.firstElementChild?.tagName).toBe("ASIDE");
  });

  it("renders an AccentLine slot", () => {
    const { container } = render(
      <SectionCard accent={<AccentLine tone="info" />} title="t">
        x
      </SectionCard>,
    );
    // The accent span has aria-hidden
    const decor = container.querySelector("[aria-hidden]");
    expect(decor).not.toBeNull();
  });
});

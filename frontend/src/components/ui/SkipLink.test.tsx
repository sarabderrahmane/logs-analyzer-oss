import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";

import { SkipLink } from "./SkipLink";

describe("<SkipLink>", () => {
  it("renders an anchor pointing to #main-content by default", () => {
    render(<SkipLink />);
    const link = screen.getByRole("link", {
      name: "Aller au contenu principal",
    });
    expect(link).toHaveAttribute("href", "#main-content");
  });

  it("respects custom targetId and label", () => {
    render(<SkipLink targetId="foo">Skip to foo</SkipLink>);
    const link = screen.getByRole("link", { name: "Skip to foo" });
    expect(link).toHaveAttribute("href", "#foo");
  });
});

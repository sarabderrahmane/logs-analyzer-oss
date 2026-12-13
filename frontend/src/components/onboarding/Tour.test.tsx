/**
 * T-F-58 — Tests Tour onboarding.
 */
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { Tour } from "./Tour";

describe("Tour", () => {
  beforeEach(() => {
    if (typeof window !== "undefined") {
      window.localStorage.clear();
    }
  });
  afterEach(() => {
    if (typeof window !== "undefined") {
      window.localStorage.clear();
    }
  });

  it("does not render when dismissed", () => {
    if (typeof window !== "undefined") {
      window.localStorage.setItem(
        "logs-analyzer.onboarding.dismissed",
        "1",
      );
    }
    const { container } = render(<Tour />);
    expect(container.firstChild).toBeNull();
  });

  it("renders first step on initialOpen", () => {
    render(<Tour forceOpen initialOpen />);
    expect(screen.getByText(/Étape 1/)).toBeInTheDocument();
    expect(screen.getByText(/Bienvenue/)).toBeInTheDocument();
  });

  it("advances steps on Next click", () => {
    render(<Tour forceOpen initialOpen />);
    fireEvent.click(screen.getByRole("button", { name: /Suivant/ }));
    expect(screen.getByText(/Étape 2/)).toBeInTheDocument();
  });

  it("dismisses on Skip click", () => {
    const { container } = render(<Tour forceOpen initialOpen />);
    fireEvent.click(screen.getByRole("button", { name: /Skip/ }));
    expect(container.querySelector('[role="dialog"]')).toBeNull();
    expect(
      window.localStorage.getItem("logs-analyzer.onboarding.dismissed"),
    ).toBe("1");
  });
});

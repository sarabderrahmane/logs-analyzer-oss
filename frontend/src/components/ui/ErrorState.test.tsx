import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { ErrorState } from "./ErrorState";

describe("<ErrorState>", () => {
  it("renders default title and description", () => {
    render(<ErrorState />);
    expect(screen.getByText("Une erreur est survenue")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toBeInTheDocument();
  });

  it("renders custom title and description", () => {
    render(<ErrorState title="Boom" description="explosion" />);
    expect(screen.getByText("Boom")).toBeInTheDocument();
    expect(screen.getByText("explosion")).toBeInTheDocument();
  });

  it("renders details inside a <pre>", () => {
    const { container } = render(<ErrorState details="stack trace" />);
    const pre = container.querySelector("pre");
    expect(pre).not.toBeNull();
    expect(pre!.textContent).toBe("stack trace");
  });

  it("calls onRetry when retry button is clicked", async () => {
    const user = userEvent.setup();
    const onRetry = vi.fn();
    render(<ErrorState onRetry={onRetry} retryLabel="Retry now" />);
    await user.click(screen.getByRole("button", { name: "Retry now" }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it("does not render a button if onRetry is undefined", () => {
    render(<ErrorState />);
    expect(screen.queryByRole("button")).toBeNull();
  });
});

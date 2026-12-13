import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { Button } from "./Button";

describe("<Button>", () => {
  it("renders a button with given label", () => {
    render(<Button>Click me</Button>);
    expect(
      screen.getByRole("button", { name: "Click me" }),
    ).toBeInTheDocument();
  });

  it("calls onClick when activated", async () => {
    const user = userEvent.setup();
    const onClick = vi.fn();
    render(<Button onClick={onClick}>Go</Button>);
    await user.click(screen.getByRole("button", { name: "Go" }));
    expect(onClick).toHaveBeenCalledTimes(1);
  });

  it("supports asChild via Slot (renders an <a>)", () => {
    render(
      <Button asChild>
        <a href="/x">link</a>
      </Button>,
    );
    const link = screen.getByRole("link", { name: "link" });
    expect(link).toBeInTheDocument();
    expect(link).toHaveAttribute("href", "/x");
  });

  it("forwards arbitrary HTML attributes (aria-label, type)", () => {
    render(
      <Button aria-label="Save document" type="submit">
        Save
      </Button>,
    );
    const btn = screen.getByRole("button", { name: "Save document" });
    expect(btn).toHaveAttribute("type", "submit");
  });

  it("applies variant classes (smoke check)", () => {
    render(<Button variant="danger">Delete</Button>);
    const btn = screen.getByRole("button", { name: "Delete" });
    // cva should produce classes that include the danger gradient stop
    expect(btn.className).toMatch(/red/);
  });

  it("respects disabled state", async () => {
    const user = userEvent.setup();
    const onClick = vi.fn();
    render(
      <Button disabled onClick={onClick}>
        Off
      </Button>,
    );
    const btn = screen.getByRole("button", { name: "Off" });
    expect(btn).toBeDisabled();
    await user.click(btn);
    expect(onClick).not.toHaveBeenCalled();
  });
});

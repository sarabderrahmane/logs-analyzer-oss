import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { Input } from "./Input";

describe("<Input>", () => {
  it("renders an input element", () => {
    render(<Input placeholder="Type" aria-label="text" />);
    expect(screen.getByRole("textbox", { name: "text" })).toBeInTheDocument();
  });

  it("accepts user typing", async () => {
    const user = userEvent.setup();
    render(<Input aria-label="my-input" />);
    const input = screen.getByRole("textbox", { name: "my-input" });
    await user.type(input, "hello");
    expect(input).toHaveValue("hello");
  });

  it("forwards ref", () => {
    let captured: HTMLInputElement | null = null;
    const refFn = (el: HTMLInputElement | null): void => {
      captured = el;
    };
    render(<Input ref={refFn} aria-label="r" />);
    expect(captured).toBeInstanceOf(HTMLInputElement);
  });

  it("applies error tone class", () => {
    render(<Input tone="error" aria-label="err" />);
    const input = screen.getByRole("textbox", { name: "err" });
    expect(input.className).toMatch(/red/);
  });

  it("applies monospaced class when requested", () => {
    render(<Input monospaced aria-label="mono" />);
    expect(
      screen.getByRole("textbox", { name: "mono" }).className,
    ).toMatch(/font-mono/);
  });
});

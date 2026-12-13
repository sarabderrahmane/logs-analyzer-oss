import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";

import { Select } from "./Select";

describe("<Select>", () => {
  it("renders a native <select>", () => {
    render(
      <Select aria-label="Bot family">
        <option value="all">All</option>
        <option value="googlebot">Googlebot</option>
      </Select>,
    );
    const select = screen.getByRole("combobox", { name: "Bot family" });
    expect(select.tagName).toBe("SELECT");
    expect(select).toBeInTheDocument();
  });

  it("forwards ref", () => {
    let captured: HTMLSelectElement | null = null;
    const refFn = (el: HTMLSelectElement | null): void => {
      captured = el;
    };
    render(
      <Select ref={refFn} aria-label="r">
        <option>x</option>
      </Select>,
    );
    expect(captured).toBeInstanceOf(HTMLSelectElement);
  });

  it("merges custom className", () => {
    render(
      <Select aria-label="cls" className="my-x">
        <option>x</option>
      </Select>,
    );
    expect(
      screen.getByRole("combobox", { name: "cls" }).className,
    ).toMatch(/my-x/);
  });
});

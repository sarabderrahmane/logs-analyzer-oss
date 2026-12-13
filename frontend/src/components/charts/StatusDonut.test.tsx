/**
 * T-F-42 — Tests StatusDonut.
 */
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { StatusDonut } from "./StatusDonut";

describe("StatusDonut", () => {
  it("renders total and slice labels", () => {
    render(
      <StatusDonut
        width={300}
        height={300}
        buckets={{ "2xx": 100, "3xx": 20, "4xx": 5, "5xx": 1 }}
      />,
    );
    expect(screen.getByText("126")).toBeInTheDocument();
    expect(screen.getByText("2xx Success")).toBeInTheDocument();
    expect(screen.getByText("4xx Client error")).toBeInTheDocument();
  });

  it("opens modal with sub-breakdown on legend click", () => {
    const { container } = render(
      <StatusDonut
        width={300}
        height={300}
        buckets={{
          "2xx": 100,
          "3xx": 20,
          "4xx": 30,
          "5xx": 1,
          detail: { 200: 90, 304: 10, 301: 15, 302: 5, 404: 25, 410: 5 },
        }}
      />,
    );
    // pick legend button (HTML <button>) for 4xx — second occurrence in DOM
    const buttons = container.querySelectorAll<HTMLButtonElement>("button[type=button]");
    const fourXx = Array.from(buttons).find((b) =>
      (b.textContent ?? "").includes("4xx Client error"),
    );
    expect(fourXx).toBeTruthy();
    fireEvent.click(fourXx!);
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByText("404")).toBeInTheDocument();
    expect(screen.getByText("410")).toBeInTheDocument();
  });

  it("modal closes when clicking close button", () => {
    const { container } = render(
      <StatusDonut
        width={300}
        height={300}
        buckets={{
          "2xx": 100,
          "3xx": 0,
          "4xx": 0,
          "5xx": 0,
          detail: { 200: 100 },
        }}
      />,
    );
    const buttons = container.querySelectorAll<HTMLButtonElement>("button[type=button]");
    const twoXx = Array.from(buttons).find((b) =>
      (b.textContent ?? "").includes("2xx Success"),
    );
    fireEvent.click(twoXx!);
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Fermer" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});

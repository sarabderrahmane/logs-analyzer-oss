import { describe, it, expect } from "vitest";

import { cn } from "./cn";

describe("cn()", () => {
  it("joins simple strings", () => {
    expect(cn("a", "b", "c")).toBe("a b c");
  });

  it("filters falsy values", () => {
    expect(cn("a", false, null, undefined, "", "b")).toBe("a b");
  });

  it("preserves 0 (numeric truthy edge case)", () => {
    // We deliberately treat 0 as a value, not as falsy.
    expect(cn("a", 0, "b")).toBe("a 0 b");
  });

  it("flattens arrays recursively", () => {
    expect(cn(["a", ["b", ["c", false]]], "d")).toBe("a b c d");
  });

  it("returns empty string when nothing valid", () => {
    expect(cn(false, null, undefined, "")).toBe("");
  });

  it("does not trim duplicates (last write wins via Tailwind ordering)", () => {
    expect(cn("p-2", "p-4")).toBe("p-2 p-4");
  });
});

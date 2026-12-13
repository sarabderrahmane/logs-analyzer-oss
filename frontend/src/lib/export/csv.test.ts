import { describe, expect, it } from "vitest";

import { escapeCsvCell, rowsToCsv } from "./csv";

describe("csv (T-F-31)", () => {
  it("escapes nothing for plain values", () => {
    expect(escapeCsvCell("hello")).toBe("hello");
    expect(escapeCsvCell(42)).toBe("42");
    expect(escapeCsvCell(null)).toBe("");
    expect(escapeCsvCell(undefined)).toBe("");
  });

  it("quotes values with comma / quote / newline", () => {
    expect(escapeCsvCell("a,b")).toBe('"a,b"');
    expect(escapeCsvCell('a"b')).toBe('"a""b"');
    expect(escapeCsvCell("a\nb")).toBe('"a\nb"');
  });

  it("serializes rows with default columns from first row", () => {
    const rows = [
      { url: "/a", hits: 10 },
      { url: "/b", hits: 5 },
    ];
    const csv = rowsToCsv(rows);
    expect(csv.split("\r\n")).toEqual(["url,hits", "/a,10", "/b,5"]);
  });

  it("respects custom columns and delimiter", () => {
    const rows = [{ url: "/a", hits: 10, template: "PDP" }];
    const csv = rowsToCsv(rows, {
      columns: ["template", "url"],
      delimiter: ";",
    });
    expect(csv).toBe("template;url\r\nPDP;/a");
  });

  it("returns header only when no rows but columns provided", () => {
    expect(rowsToCsv([], { columns: ["a", "b"] })).toBe("a,b");
  });
});

import { describe, expect, it } from "vitest";

import {
  SIZE_TO_COL_SPAN,
  WIDGETS,
  defaultLayout,
  getWidget,
} from "./widgets";

describe("dashboard/widgets", () => {
  it("registers a non-trivial number of widgets (≥ 8)", () => {
    expect(WIDGETS.length).toBeGreaterThanOrEqual(8);
  });

  it("widget ids are unique", () => {
    const ids = WIDGETS.map((w) => w.id);
    expect(new Set(ids).size).toBe(ids.length);
  });

  it("every widget has a Component, title, and category", () => {
    for (const w of WIDGETS) {
      // Component peut être un function component direct ou un
      // LoadableComponent (next/dynamic) — les deux sont rendables.
      expect(["function", "object"]).toContain(typeof w.Component);
      expect(w.Component).toBeTruthy();
      expect(w.title.length).toBeGreaterThan(0);
      expect(["kpi", "chart", "table"]).toContain(w.category);
    }
  });

  it("includes the four mandatory KPI cards", () => {
    const kpiIds = WIDGETS.filter((w) => w.category === "kpi").map(
      (w) => w.id,
    );
    expect(kpiIds).toEqual(
      expect.arrayContaining([
        "kpi-total-hits",
        "kpi-googlebot-share",
        "kpi-ai-bots-share",
        "kpi-active-seo-ratio",
      ]),
    );
  });

  it("getWidget returns the matching definition", () => {
    expect(getWidget("kpi-total-hits")?.title).toBe("Hits totaux");
    expect(getWidget("nope")).toBeUndefined();
  });

  it("defaultLayout returns ids that all exist in the registry", () => {
    const layout = defaultLayout();
    expect(layout.length).toBeGreaterThan(0);
    for (const id of layout) {
      expect(getWidget(id)).toBeDefined();
    }
  });

  it("SIZE_TO_COL_SPAN covers every size", () => {
    for (const w of WIDGETS) {
      expect(SIZE_TO_COL_SPAN[w.defaultSize]).toBeDefined();
    }
  });
});

import { afterEach, beforeEach, describe, expect, it } from "vitest";

import {
  DASHBOARD_STORAGE_PREFIX,
  clearDashboard,
  dashboardKey,
  loadDashboard,
  newInstanceId,
  saveDashboard,
} from "./persistence";

const SESSION = "abcdef01-2345-6789-abcd-ef0123456789";

describe("dashboard/persistence", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });
  afterEach(() => {
    window.localStorage.clear();
  });

  it("uses the session-scoped key", () => {
    expect(dashboardKey(SESSION)).toBe(`${DASHBOARD_STORAGE_PREFIX}${SESSION}`);
  });

  it("returns null when nothing is stored", () => {
    expect(loadDashboard(SESSION)).toBeNull();
  });

  it("returns null when storage contains junk JSON", () => {
    window.localStorage.setItem(dashboardKey(SESSION), "{not json");
    expect(loadDashboard(SESSION)).toBeNull();
  });

  it("returns null when stored payload has no widgets array", () => {
    window.localStorage.setItem(
      dashboardKey(SESSION),
      JSON.stringify({ updatedAt: "now" }),
    );
    expect(loadDashboard(SESSION)).toBeNull();
  });

  it("saves and reloads a layout round-trip", () => {
    const layout = saveDashboard(SESSION, [
      { instanceId: "i1", widgetId: "kpi-total-hits" },
      { instanceId: "i2", widgetId: "chart-bot-crawl-timeline" },
    ]);
    expect(layout.widgets).toHaveLength(2);
    expect(typeof layout.updatedAt).toBe("string");

    const reloaded = loadDashboard(SESSION);
    expect(reloaded?.widgets).toHaveLength(2);
    expect(reloaded?.widgets[0].widgetId).toBe("kpi-total-hits");
  });

  it("clearDashboard removes the session entry", () => {
    saveDashboard(SESSION, [{ instanceId: "i1", widgetId: "x" }]);
    expect(loadDashboard(SESSION)).not.toBeNull();
    clearDashboard(SESSION);
    expect(loadDashboard(SESSION)).toBeNull();
  });

  it("newInstanceId returns unique strings", () => {
    const seen = new Set<string>();
    for (let i = 0; i < 50; i++) {
      seen.add(newInstanceId());
    }
    expect(seen.size).toBe(50);
  });
});

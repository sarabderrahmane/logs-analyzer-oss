import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import {
  DEFAULT_TABLE_PREFERENCES,
  loadTablePreferences,
  saveTablePreferences,
  useTablePreferences,
} from "./useTablePreferences";

describe("useTablePreferences (T-F-28)", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });
  afterEach(() => {
    window.localStorage.clear();
  });

  it("returns defaults when nothing in localStorage", () => {
    const { result } = renderHook(() => useTablePreferences("s1", "top"));
    expect(result.current[0]).toEqual(DEFAULT_TABLE_PREFERENCES);
  });

  it("hydrates from localStorage on mount", () => {
    saveTablePreferences("s1", "top", {
      ...DEFAULT_TABLE_PREFERENCES,
      sorting: [{ id: "hits", desc: true }],
    });
    const { result } = renderHook(() => useTablePreferences("s1", "top"));
    // After mount, useEffect hydrates synchronously in tests
    expect(result.current[0].sorting).toEqual([{ id: "hits", desc: true }]);
  });

  it("persists changes to localStorage after debounce", async () => {
    const { result } = renderHook(() =>
      useTablePreferences("s1", "top", { debounceMs: 0 }),
    );
    act(() => {
      result.current[1]({
        ...DEFAULT_TABLE_PREFERENCES,
        columnVisibility: { url: false },
      });
    });
    // wait a tick for setTimeout(0)
    await new Promise((r) => setTimeout(r, 5));
    const persisted = loadTablePreferences("s1", "top");
    expect(persisted.columnVisibility).toEqual({ url: false });
  });

  it("scopes per (scope, tableKey)", async () => {
    saveTablePreferences("a", "t1", {
      ...DEFAULT_TABLE_PREFERENCES,
      sorting: [{ id: "x", desc: false }],
    });
    saveTablePreferences("b", "t1", {
      ...DEFAULT_TABLE_PREFERENCES,
      sorting: [{ id: "y", desc: true }],
    });
    expect(loadTablePreferences("a", "t1").sorting).toEqual([
      { id: "x", desc: false },
    ]);
    expect(loadTablePreferences("b", "t1").sorting).toEqual([
      { id: "y", desc: true },
    ]);
  });

  it("ignores corrupted JSON in localStorage", () => {
    window.localStorage.setItem("dt-prefs::s1::top", "{not json");
    const prefs = loadTablePreferences("s1", "top");
    expect(prefs).toEqual(DEFAULT_TABLE_PREFERENCES);
  });

  it("does not persist when enabled=false", async () => {
    const { result } = renderHook(() =>
      useTablePreferences("s1", "top", { enabled: false, debounceMs: 0 }),
    );
    act(() => {
      result.current[1]({
        ...DEFAULT_TABLE_PREFERENCES,
        sorting: [{ id: "x", desc: true }],
      });
    });
    await new Promise((r) => setTimeout(r, 5));
    expect(window.localStorage.getItem("dt-prefs::s1::top")).toBeNull();
  });
});

import { describe, expect, it } from "vitest";

import { PRESETS, getPresetById } from "./presets";
import { queryStateToParams } from "./queryBuilder/types";

describe("presets (T-F-34)", () => {
  it("exposes exactly 12 presets", () => {
    expect(PRESETS).toHaveLength(12);
  });

  it("each preset has unique id, name, description, build()", () => {
    const ids = new Set<string>();
    for (const p of PRESETS) {
      expect(typeof p.id).toBe("string");
      expect(p.id.length).toBeGreaterThan(0);
      expect(typeof p.name).toBe("string");
      expect(typeof p.description).toBe("string");
      expect(typeof p.build).toBe("function");
      expect(ids.has(p.id)).toBe(false);
      ids.add(p.id);
    }
  });

  it("each preset builds a valid QueryState (groups present)", () => {
    for (const p of PRESETS) {
      const state = p.build();
      expect(state).toBeTruthy();
      expect(Array.isArray(state.groups)).toBe(true);
      expect(state.groups.length).toBeGreaterThanOrEqual(1);
      // queryStateToParams must not throw on the produced state.
      expect(() => queryStateToParams(state)).not.toThrow();
    }
  });

  it("getPresetById finds a known preset", () => {
    expect(getPresetById("top-crawl-waste")).toBeDefined();
    expect(getPresetById("does-not-exist")).toBeUndefined();
  });

  it("Top crawl waste preset uses status >= 400", () => {
    const state = getPresetById("top-crawl-waste")!.build();
    const params = queryStateToParams(state);
    expect(params.status_min).toBe(400);
  });

  it("Googlebot 5xx preset filters by bot=googlebot AND status range", () => {
    const state = getPresetById("googlebot-5xx")!.build();
    const params = queryStateToParams(state);
    expect(params.bot_family).toBe("googlebot");
    expect(params.status_min).toBe(500);
    expect(params.status_max).toBe(599);
  });
});

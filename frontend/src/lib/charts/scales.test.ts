/**
 * T-F-35 — Tests niceTicks (bug fixé sur puissances de 10).
 */
import { describe, expect, it } from "vitest";

import { formatAxisNumber, niceTicks } from "./scales";

describe("niceTicks", () => {
  it("retourne [0] pour max <= 0", () => {
    expect(niceTicks(0)).toEqual([0]);
    expect(niceTicks(-5)).toEqual([0]);
  });

  it("0 to 1 : pas trop de ticks", () => {
    const t = niceTicks(1);
    expect(t[0]).toBe(0);
    expect(t.at(-1)).toBeGreaterThanOrEqual(1);
    expect(t.length).toBeLessThanOrEqual(7);
  });

  it("0 to 5 : ticks entiers", () => {
    const t = niceTicks(5);
    expect(t).toContain(0);
    expect(t.at(-1)).toBeGreaterThanOrEqual(5);
  });

  it("0 to 10 (puissance de 10 — bug fixé) : >= 4 ticks", () => {
    const t = niceTicks(10);
    expect(t.length).toBeGreaterThanOrEqual(4);
    expect(t[0]).toBe(0);
    expect(t.at(-1)).toBeGreaterThanOrEqual(10);
  });

  it("0 to 100 (puissance de 10 — bug fixé) : >= 4 ticks", () => {
    const t = niceTicks(100);
    expect(t.length).toBeGreaterThanOrEqual(4);
    expect(t[0]).toBe(0);
    expect(t.at(-1)).toBeGreaterThanOrEqual(100);
  });

  it("0 to 1000 (puissance de 10 — bug fixé) : >= 4 ticks", () => {
    const t = niceTicks(1000);
    expect(t.length).toBeGreaterThanOrEqual(4);
    expect(t[0]).toBe(0);
    expect(t.at(-1)).toBeGreaterThanOrEqual(1000);
  });

  it("0 to 10000 (puissance de 10 — bug fixé) : >= 4 ticks", () => {
    const t = niceTicks(10000);
    expect(t.length).toBeGreaterThanOrEqual(4);
  });

  it("ticks sont monotones croissants", () => {
    const t = niceTicks(73);
    for (let i = 1; i < t.length; i++) {
      expect(t[i]!).toBeGreaterThan(t[i - 1]!);
    }
  });

  it("respecte target ticks ±2", () => {
    const t = niceTicks(47, 5);
    expect(t.length).toBeGreaterThanOrEqual(3);
    expect(t.length).toBeLessThanOrEqual(8);
  });

  it("gère les valeurs très grandes", () => {
    const t = niceTicks(1_500_000);
    expect(t[0]).toBe(0);
    expect(t.at(-1)).toBeGreaterThanOrEqual(1_500_000);
  });
});

describe("formatAxisNumber", () => {
  it("formatte 0 sans suffixe", () => {
    expect(formatAxisNumber(0)).toBe("0");
  });

  it("formatte petit nombre avec locale fr", () => {
    expect(formatAxisNumber(42)).toMatch(/42/);
  });

  it("formatte K", () => {
    expect(formatAxisNumber(1500)).toBe("1.5K");
    expect(formatAxisNumber(15000)).toBe("15K");
  });

  it("formatte M", () => {
    expect(formatAxisNumber(2_500_000)).toBe("2.5M");
  });

  it("formatte B", () => {
    expect(formatAxisNumber(3_200_000_000)).toBe("3.2B");
  });
});

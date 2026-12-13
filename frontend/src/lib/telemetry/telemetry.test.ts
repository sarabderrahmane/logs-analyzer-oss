/**
 * T-F-59 — Tests télémétrie helpers.
 */
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import {
  buildEvent,
  getConsent,
  getInstallId,
  rotateInstallId,
  setConsent,
} from "./telemetry";

describe("telemetry", () => {
  beforeEach(() => {
    if (typeof window !== "undefined") {
      window.localStorage.clear();
    }
  });
  afterEach(() => {
    if (typeof window !== "undefined") {
      window.localStorage.clear();
    }
  });

  it("getConsent default = unset", () => {
    expect(getConsent()).toBe("unset");
  });

  it("setConsent persists", () => {
    setConsent("granted");
    expect(getConsent()).toBe("granted");
  });

  it("buildEvent returns null when consent != granted", () => {
    setConsent("denied");
    expect(buildEvent("foo")).toBeNull();
  });

  it("buildEvent returns event when consent granted", () => {
    setConsent("granted");
    const evt = buildEvent("session_start");
    expect(evt).not.toBeNull();
    expect(evt!.event).toBe("session_start");
    expect(typeof evt!.install_id).toBe("string");
    expect(evt!.install_id.length).toBeGreaterThan(5);
  });

  it("rotateInstallId regenerates id", () => {
    const id1 = getInstallId();
    rotateInstallId();
    const id2 = getInstallId();
    expect(id1).not.toBe(id2);
  });
});

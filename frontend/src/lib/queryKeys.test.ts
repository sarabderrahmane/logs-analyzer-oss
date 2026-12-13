import { describe, it, expect } from "vitest";

import { queryKeys } from "./queryKeys";

describe("queryKeys.sessions", () => {
  it("namespaces all keys under 'sessions'", () => {
    expect(queryKeys.sessions.all[0]).toBe("sessions");
    expect(queryKeys.sessions.detail("abc")[0]).toBe("sessions");
  });

  it("produces hierarchical keys for invalidation", () => {
    const list = queryKeys.sessions.list();
    const detail = queryKeys.sessions.detail("abc");
    // both should start with the 'sessions' namespace
    expect(list[0]).toBe("sessions");
    expect(detail[0]).toBe("sessions");
    expect(detail).toContain("abc");
  });

  it("differentiates timeline keys by bot family", () => {
    const a = queryKeys.sessions.timeline("s1", "googlebot");
    const b = queryKeys.sessions.timeline("s1", "gptbot");
    expect(a).not.toEqual(b);
  });

  it("uses 'all' fallback when no bot is provided", () => {
    expect(queryKeys.sessions.timeline("s1")).toContain("all");
  });

  it("encodes top-urls params in the key", () => {
    const k1 = queryKeys.sessions.topUrls("s1", { per_page: 25 });
    const k2 = queryKeys.sessions.topUrls("s1", { per_page: 50 });
    expect(k1).not.toEqual(k2);
  });

  it("differentiates orphans / stale / sample-hits keys", () => {
    expect(queryKeys.sessions.orphans("s1")).toContain("orphans");
    expect(queryKeys.sessions.stale("s1")).toContain("stale");
    expect(queryKeys.sessions.sampleHits("s1")).toContain("sample-hits");
    expect(queryKeys.sessions.byTemplate("s1")).toContain("by-template");
    expect(queryKeys.sessions.mobileFirst("s1")).toContain("mobile-first");
    expect(queryKeys.sessions.ttfb("s1")).toContain("ttfb");
  });
});

describe("queryKeys.jobs", () => {
  it("scopes detail by job id", () => {
    expect(queryKeys.jobs.detail("j1")).toEqual(["jobs", "j1"]);
  });
});

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  fetchJsonOrUnavailable,
  fetchJsonStrict,
  isUnavailable,
} from "./queries";

function mockFetch(response: Partial<Response> | (() => never)) {
  const fn = vi.fn(async () => {
    if (typeof response === "function") response();
    return response as Response;
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}

describe("fetchJsonOrUnavailable", () => {
  it("returns parsed JSON on 200", async () => {
    mockFetch({
      ok: true,
      status: 200,
      json: async () => ({ x: 1 }),
    } as Partial<Response>);
    const result = await fetchJsonOrUnavailable<{ x: number }>("/foo");
    expect(isUnavailable(result)).toBe(false);
    expect((result as { x: number }).x).toBe(1);
  });

  it("returns unavailable{not_found} on 404", async () => {
    mockFetch({
      ok: false,
      status: 404,
      text: async () => "not found",
    } as Partial<Response>);
    const result = await fetchJsonOrUnavailable("/missing");
    expect(isUnavailable(result)).toBe(true);
    expect((result as { reason: string }).reason).toBe("not_found");
  });

  it("returns unavailable{network} on fetch throw", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new Error("offline");
      }),
    );
    const result = await fetchJsonOrUnavailable("/foo");
    expect(isUnavailable(result)).toBe(true);
    expect((result as { reason: string }).reason).toBe("network");
  });

  it("throws on 401 / 403 / 422 / 500 with detail", async () => {
    const fakeRes = (status: number, detail: string) =>
      ({
        ok: false,
        status,
        text: async () => JSON.stringify({ detail }),
      }) as Partial<Response>;

    for (const status of [401, 403, 422, 500]) {
      mockFetch(fakeRes(status, `simulated ${status}`));
      await expect(fetchJsonOrUnavailable("/boom")).rejects.toThrow(
        new RegExp(`${status}.*simulated ${status}`),
      );
    }
  });

  it("returns {} on 204", async () => {
    mockFetch({ ok: true, status: 204 } as Partial<Response>);
    const result = await fetchJsonOrUnavailable("/empty");
    expect(result).toEqual({});
  });
});

describe("fetchJsonStrict", () => {
  it("throws on every non-OK status (no unavailable fallback)", async () => {
    mockFetch({
      ok: false,
      status: 404,
      text: async () => "missing",
    } as Partial<Response>);
    await expect(fetchJsonStrict("/foo")).rejects.toThrow(/404/);
  });

  it("returns parsed JSON on 200", async () => {
    mockFetch({
      ok: true,
      status: 200,
      json: async () => ({ ok: true }),
    } as Partial<Response>);
    const result = await fetchJsonStrict<{ ok: boolean }>("/foo");
    expect(result.ok).toBe(true);
  });
});

describe("_fetchWithAuth — 401 résiduel (le refresh vit dans le proxy BFF)", () => {
  // Le proxy /api/[...path] gère Bearer + refresh côté serveur. Côté
  // client il ne reste qu'une décision : 401 avec une session active
  // (cookie la_role) → redirect login ; 401 sans session (mode dev sans
  // auth) → on laisse l'appelant gérer. On mock window.location.assign
  // pour observer le redirect sans naviguer.
  let assignSpy: ReturnType<typeof vi.fn>;

  function clearRoleCookie() {
    document.cookie = "la_role=; path=/; expires=Thu, 01 Jan 1970 00:00:00 GMT";
  }

  beforeEach(() => {
    clearRoleCookie();
    assignSpy = vi.fn();
    Object.defineProperty(window, "location", {
      configurable: true,
      value: {
        ...window.location,
        pathname: "/sessions",
        assign: assignSpy,
      },
    });
  });
  afterEach(() => {
    clearRoleCookie();
    vi.unstubAllGlobals();
  });

  function fetch401() {
    const fn = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "expired" }), { status: 401 }),
    );
    vi.stubGlobal("fetch", fn);
    return fn;
  }

  it("redirects to /login on 401 when a session was active", async () => {
    document.cookie = "la_role=admin; path=/";
    const fetchFn = fetch401();

    await expect(
      fetchJsonOrUnavailable("/api/v1/something"),
    ).rejects.toThrow(/401/);
    // Un seul fetch : pas de refresh côté client, c'est le proxy qui l'a
    // déjà tenté avant de laisser passer le 401.
    expect(fetchFn).toHaveBeenCalledTimes(1);
    expect(assignSpy).toHaveBeenCalledWith("/login");
  });

  it("does NOT redirect on 401 without a session (dev mode / anon)", async () => {
    const fetchFn = fetch401();

    await expect(
      fetchJsonOrUnavailable("/api/v1/something"),
    ).rejects.toThrow(/401/);
    expect(fetchFn).toHaveBeenCalledTimes(1);
    expect(assignSpy).not.toHaveBeenCalled();
  });

  it("fetchJsonStrict applique la même règle", async () => {
    document.cookie = "la_role=editor; path=/";
    fetch401();

    await expect(
      fetchJsonStrict("/api/v1/x", { method: "POST" }),
    ).rejects.toThrow(/401/);
    expect(assignSpy).toHaveBeenCalledWith("/login");
  });
});

describe("isUnavailable", () => {
  it("narrows the type correctly", () => {
    const u = { unavailable: true as const, reason: "network" as const };
    expect(isUnavailable(u)).toBe(true);
    expect(isUnavailable({ foo: 1 })).toBe(false);
    expect(isUnavailable(undefined)).toBe(false);
    expect(isUnavailable(null)).toBe(false);
  });
});

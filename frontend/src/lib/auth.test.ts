/**
 * BFF auth (audit P0.1) — tests pour ``lib/auth.ts``.
 *
 * Les tokens sont désormais des cookies ``HttpOnly`` invisibles au JS ;
 * côté client il ne reste que le cookie lisible ``la_role`` (état de
 * session) et les appels aux route handlers ``/api/auth/*``. Vitest
 * tourne en jsdom — ``document.cookie`` est disponible.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { getSessionRole, hasSession, login, logout } from "./auth";

function clearRoleCookie() {
  document.cookie = "la_role=; path=/; expires=Thu, 01 Jan 1970 00:00:00 GMT";
}

describe("lib/auth — session state (cookie la_role)", () => {
  beforeEach(() => {
    clearRoleCookie();
  });
  afterEach(() => {
    clearRoleCookie();
    vi.restoreAllMocks();
  });

  it("returns null / false when no session cookie", () => {
    expect(getSessionRole()).toBeNull();
    expect(hasSession()).toBe(false);
  });

  it("reads the role from the la_role cookie", () => {
    document.cookie = "la_role=admin; path=/";
    expect(getSessionRole()).toBe("admin");
    expect(hasSession()).toBe(true);
  });

  it("decodes URI-encoded role values", () => {
    document.cookie = `la_role=${encodeURIComponent("editor")}; path=/`;
    expect(getSessionRole()).toBe("editor");
  });
});

describe("lib/auth — login", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  function mockFetch(status: number, body: Record<string, unknown>) {
    return vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(new Response(JSON.stringify(body), { status }));
  }

  it("posts credentials to the BFF route (never the backend directly)", async () => {
    const fetchSpy = mockFetch(200, { role: "admin" });
    const result = await login("a@b.c", "pw");

    expect(result).toEqual({ ok: true, status: 200, role: "admin" });
    expect(fetchSpy).toHaveBeenCalledTimes(1);
    const [url, init] = fetchSpy.mock.calls[0];
    expect(url).toBe("/api/auth/login");
    expect(JSON.parse((init as RequestInit).body as string)).toEqual({
      email: "a@b.c",
      password: "pw",
    });
  });

  it("never receives tokens in the response body", async () => {
    mockFetch(200, { role: "admin" });
    const result = await login("a@b.c", "pw");
    expect(JSON.stringify(result)).not.toContain("token");
  });

  it("maps 401 to ok=false with status", async () => {
    mockFetch(401, { detail: "bad credentials" });
    const result = await login("a@b.c", "wrong");
    expect(result.ok).toBe(false);
    expect(result.status).toBe(401);
    expect(result.message).toBe("bad credentials");
  });

  it("maps 503 (auth not configured) with backend message", async () => {
    mockFetch(503, { message: "auth is not configured" });
    const result = await login("a@b.c", "pw");
    expect(result.ok).toBe(false);
    expect(result.status).toBe(503);
    expect(result.message).toBe("auth is not configured");
  });
});

describe("lib/auth — logout", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("posts to the BFF logout route with keepalive", async () => {
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(new Response(JSON.stringify({ ok: true }), { status: 200 }));

    await logout();

    expect(fetchSpy).toHaveBeenCalledTimes(1);
    const [url, init] = fetchSpy.mock.calls[0];
    expect(url).toBe("/api/auth/logout");
    expect((init as RequestInit).method).toBe("POST");
    expect((init as RequestInit).keepalive).toBe(true);
  });

  it("swallows network errors (best-effort)", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new Error("offline"));
    await expect(logout()).resolves.toBeUndefined();
  });
});

import { describe, expect, it, vi, beforeEach, afterEach } from "vitest";

import { apiClient, createApiClient, unwrap } from "./api-client";

describe("api-client (T-F-15)", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.clearAllMocks();
  });

  it("apiClient is defined and exposes typed methods", () => {
    expect(apiClient).toBeDefined();
    expect(typeof apiClient.GET).toBe("function");
    expect(typeof apiClient.POST).toBe("function");
    expect(typeof apiClient.DELETE).toBe("function");
  });

  it("createApiClient accepts a custom baseUrl", () => {
    const c = createApiClient({ baseUrl: "https://example.test" });
    expect(c).toBeDefined();
    expect(typeof c.GET).toBe("function");
  });

  it("unwrap returns data on success", async () => {
    const mockResponse = new Response(JSON.stringify({ ok: true }), {
      status: 200,
    });
    const result = unwrap(
      Promise.resolve({ data: { id: "abc" }, response: mockResponse }),
    );
    await expect(result).resolves.toEqual({ id: "abc" });
  });

  it("unwrap throws on API error", async () => {
    const mockResponse = new Response("oops", { status: 500 });
    const result = unwrap(
      Promise.resolve({
        error: { detail: "internal" },
        response: mockResponse,
      }),
    );
    await expect(result).rejects.toThrow(/internal/);
  });

  it("unwrap throws when data is empty and response not ok", async () => {
    const mockResponse = new Response("", { status: 404 });
    const result = unwrap(Promise.resolve({ response: mockResponse }));
    await expect(result).rejects.toThrow(/HTTP 404/);
  });
});

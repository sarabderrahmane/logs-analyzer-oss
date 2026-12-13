import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";

import * as api from "./api";

describe("api fetch wrappers", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockReset();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("listSessions calls /api/v1/sessions and returns Page<Session>", async () => {
    fetchMock.mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        items: [{ id: "abc" }],
        total: 1,
        page: 1,
        per_page: 50,
        pages: 1,
        has_next: false,
        has_prev: false,
      }),
    } as Response);
    const page = await api.listSessions();
    expect(page.items).toHaveLength(1);
    expect(page.total).toBe(1);
    const url = fetchMock.mock.calls[0][0] as string;
    expect(url.endsWith("/api/v1/sessions")).toBe(true);
  });

  it("listSessions forwards page/per_page/sort", async () => {
    fetchMock.mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        items: [],
        total: 0,
        page: 2,
        per_page: 10,
        pages: 0,
        has_next: false,
        has_prev: true,
      }),
    } as Response);
    await api.listSessions({ page: 2, per_page: 10, sort: "label:asc" });
    const url = fetchMock.mock.calls[0][0] as string;
    expect(url).toContain("page=2");
    expect(url).toContain("per_page=10");
    expect(url).toContain("sort=label%3Aasc");
  });

  it("throws an Error containing the status when fetch fails", async () => {
    fetchMock.mockResolvedValueOnce({
      ok: false,
      status: 500,
      text: async () => "boom",
    } as Response);
    await expect(api.getSession("xyz")).rejects.toThrowError(/500/);
  });

  it("createSession posts JSON body", async () => {
    fetchMock.mockResolvedValueOnce({
      ok: true,
      json: async () => ({ id: "new" }),
    } as Response);
    await api.createSession({ label: "L", site_url: "https://x" });
    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body as string)).toEqual({
      label: "L",
      site_url: "https://x",
    });
  });
});

describe("api analytics getters", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockReset();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  function okJson<T>(value: T): Response {
    return {
      ok: true,
      json: async () => value,
    } as Response;
  }

  it("getStats hits /stats", async () => {
    fetchMock.mockResolvedValueOnce(okJson({ ok: true }));
    await api.getStats("s1");
    expect(fetchMock.mock.calls[0][0]).toMatch(/\/api\/v1\/sessions\/s1\/stats$/);
  });

  it("getBots hits /bots", async () => {
    fetchMock.mockResolvedValueOnce(okJson([]));
    await api.getBots("s1");
    expect(fetchMock.mock.calls[0][0]).toMatch(/\/api\/v1\/sessions\/s1\/bots$/);
  });

  it("getBots forwards segment params", async () => {
    fetchMock.mockResolvedValueOnce(okJson([]));
    await api.getBots("s1", { section: "produits" });
    expect(fetchMock.mock.calls[0][0]).toMatch(
      /\/api\/v1\/sessions\/s1\/bots\?section=produits$/,
    );
  });

  it("getWaste passes bot_family default googlebot", async () => {
    fetchMock.mockResolvedValueOnce(okJson({}));
    await api.getWaste("s1");
    expect(fetchMock.mock.calls[0][0]).toMatch(/bot_family=googlebot/);
  });

  it("getWaste accepts custom bot_family", async () => {
    fetchMock.mockResolvedValueOnce(okJson({}));
    await api.getWaste("s1", "gptbot");
    expect(fetchMock.mock.calls[0][0]).toMatch(/bot_family=gptbot/);
  });

  it("getWaste forwards segment params", async () => {
    fetchMock.mockResolvedValueOnce(okJson({}));
    await api.getWaste("s1", "googlebot", { status_min: 500 });
    expect(fetchMock.mock.calls[0][0]).toMatch(
      /\/api\/v1\/sessions\/s1\/waste\?status_min=500&bot_family=googlebot$/,
    );
  });

  it("getTimeline omits ?bot_family if not provided", async () => {
    fetchMock.mockResolvedValueOnce(okJson([]));
    await api.getTimeline("s1");
    expect(fetchMock.mock.calls[0][0]).not.toMatch(/bot_family=/);
  });

  it("getTimeline appends ?bot_family if provided", async () => {
    fetchMock.mockResolvedValueOnce(okJson([]));
    await api.getTimeline("s1", "googlebot");
    expect(fetchMock.mock.calls[0][0]).toMatch(/bot_family=googlebot/);
  });

  it("getTimeline forwards segment params", async () => {
    fetchMock.mockResolvedValueOnce(okJson([]));
    await api.getTimeline("s1", "googlebot", { section: "produits" });
    expect(fetchMock.mock.calls[0][0]).toMatch(
      /\/api\/v1\/sessions\/s1\/timeline\?section=produits&bot_family=googlebot$/,
    );
  });

  it("getFrequency hits /frequency", async () => {
    fetchMock.mockResolvedValueOnce(okJson({}));
    await api.getFrequency("s1");
    expect(fetchMock.mock.calls[0][0]).toMatch(/\/api\/v1\/sessions\/s1\/frequency$/);
  });

  it("getFrequency forwards segment params", async () => {
    fetchMock.mockResolvedValueOnce(okJson({}));
    await api.getFrequency("s1", {
      botFamily: "googlebot",
      params: { status_min: 500 },
    });
    expect(fetchMock.mock.calls[0][0]).toMatch(
      /\/api\/v1\/sessions\/s1\/frequency\?status_min=500&bot_family=googlebot$/,
    );
  });

  it("getTopUrls passes per_page and returns Page<T>", async () => {
    fetchMock.mockResolvedValueOnce(
      okJson({
        items: [],
        total: 0,
        page: 1,
        per_page: 50,
        pages: 0,
        has_next: false,
        has_prev: false,
      }),
    );
    await api.getTopUrls("s1", 50);
    expect(fetchMock.mock.calls[0][0]).toMatch(/per_page=50/);
  });

  it("getTopUrls forwards segment params", async () => {
    fetchMock.mockResolvedValueOnce(
      okJson({
        items: [],
        total: 0,
        page: 1,
        per_page: 25,
        pages: 0,
        has_next: false,
        has_prev: false,
      }),
    );
    await api.getTopUrls("s1", 25, {
      params: { bot_family: "googlebot", status_min: 500 },
    });
    const url = String(fetchMock.mock.calls[0][0]);
    expect(url).toContain("bot_family=googlebot");
    expect(url).toContain("status_min=500");
    expect(url).toContain("per_page=25");
  });

  it("getJob hits /api/v1/jobs/{id}", async () => {
    fetchMock.mockResolvedValueOnce(okJson({}));
    await api.getJob("j1");
    expect(fetchMock.mock.calls[0][0]).toMatch(/\/api\/v1\/jobs\/j1$/);
  });

  it("listJobs passes per_page and returns Page<Job>", async () => {
    fetchMock.mockResolvedValueOnce(
      okJson({
        items: [],
        total: 0,
        page: 1,
        per_page: 20,
        pages: 0,
        has_next: false,
        has_prev: false,
      }),
    );
    await api.listJobs(20);
    expect(fetchMock.mock.calls[0][0]).toMatch(/per_page=20/);
  });

  it("deleteSession sends DELETE", async () => {
    fetchMock.mockResolvedValueOnce({ ok: true } as Response);
    await api.deleteSession("s1");
    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect(init.method).toBe("DELETE");
  });

  it("deleteSession throws on 4xx", async () => {
    fetchMock.mockResolvedValueOnce({ ok: false, status: 404 } as Response);
    await expect(api.deleteSession("s1")).rejects.toThrow(/404/);
  });
});

describe("api.uploadLogs", () => {
  let originalXHR: typeof globalThis.XMLHttpRequest;

  // Mock minimal de XMLHttpRequest. On capture la dernière instance pour
  // pouvoir piloter ses callbacks depuis le test.
  class MockUpload {
    _onprogress: ((e: ProgressEvent) => void) | undefined;
    addEventListener(name: string, cb: (e: ProgressEvent) => void) {
      if (name === "progress") this._onprogress = cb;
    }
  }
  class MockXHR {
    static last: MockXHR | null = null;
    upload: MockUpload;
    private _onload?: () => void;
    private _onerror?: () => void;
    private _onabort?: () => void;
    status = 0;
    response: unknown = null;
    responseType = "";
    constructor() {
      MockXHR.last = this;
      this.upload = new MockUpload();
    }
    addEventListener(name: string, cb: () => void) {
      if (name === "load") this._onload = cb;
      else if (name === "error") this._onerror = cb;
      else if (name === "abort") this._onabort = cb;
    }
    open(_method: string, _url: string) {}
    send(_body: unknown) {}
    triggerProgress(loaded: number, total: number) {
      this.upload._onprogress?.({
        loaded,
        total,
        lengthComputable: true,
      } as ProgressEvent);
    }
    finishLoad(status: number, response: unknown) {
      this.status = status;
      this.response = response;
      this._onload?.();
    }
    triggerError() {
      this._onerror?.();
    }
    triggerAbort() {
      this._onabort?.();
    }
  }

  beforeEach(() => {
    originalXHR = globalThis.XMLHttpRequest;
    // @ts-expect-error — assignation directe pour le test
    globalThis.XMLHttpRequest = MockXHR;
  });
  afterEach(() => {
    globalThis.XMLHttpRequest = originalXHR;
  });

  it("resolves with the 202 response payload", async () => {
    const file = new File(["abc"], "logs.gz");
    const promise = api.uploadLogs("s1", file);
    // wait microtask so xhr is created
    await Promise.resolve();
    const xhr = MockXHR.last!;
    xhr.finishLoad(202, { job_id: "j1", session_id: "s1" });
    const accepted = await promise;
    expect(accepted.job_id).toBe("j1");
  });

  it("calls onProgress with loaded/total", async () => {
    const file = new File(["abc"], "logs.gz");
    const onProgress = vi.fn();
    const promise = api.uploadLogs("s1", file, onProgress);
    await Promise.resolve();
    const xhr = MockXHR.last!;
    xhr.triggerProgress(50, 100);
    expect(onProgress).toHaveBeenCalledWith(50, 100);
    xhr.finishLoad(202, { job_id: "j1" });
    await promise;
  });

  it("rejects on non-202 4xx status (no retry)", async () => {
    const file = new File(["abc"], "logs.gz");
    // 413 = client error → uploader throws after 1 attempt (no retry on 4xx)
    const promise = api.uploadLogs("s1", file);
    await Promise.resolve();
    const xhr = MockXHR.last!;
    xhr.finishLoad(413, "too large");
    await expect(promise).rejects.toThrow(/413/);
  });

  // Note : les comportements network/abort/retry sont testés finement
  // dans `uploader.test.ts`. uploadLogs n'est plus qu'un thin wrapper.
});

describe("api.streamJob", () => {
  let originalES: typeof globalThis.EventSource;

  class MockES {
    static last: MockES | null = null;
    private listeners: Record<string, ((e: MessageEvent | Event) => void)[]> = {};
    closed = false;
    constructor(public url: string) {
      MockES.last = this;
    }
    addEventListener(name: string, cb: (e: MessageEvent | Event) => void) {
      (this.listeners[name] ??= []).push(cb);
    }
    close() {
      this.closed = true;
    }
    fire(name: string, data?: string) {
      const ev = data
        ? ({ data } as MessageEvent)
        : ({} as Event);
      (this.listeners[name] ?? []).forEach((cb) => cb(ev));
    }
  }

  beforeEach(() => {
    originalES = globalThis.EventSource;
    // @ts-expect-error — install mock
    globalThis.EventSource = MockES;
  });
  afterEach(() => {
    globalThis.EventSource = originalES;
  });

  it("invokes onUpdate on update events", () => {
    const onUpdate = vi.fn();
    api.streamJob("j1", onUpdate);
    MockES.last!.fire("update", JSON.stringify({ id: "j1", state: "running" }));
    expect(onUpdate).toHaveBeenCalledWith(
      expect.objectContaining({ state: "running" }),
    );
  });

  it("invokes onTerminal and closes when state=done", () => {
    const onTerminal = vi.fn();
    api.streamJob("j1", () => undefined, onTerminal);
    const es = MockES.last!;
    es.fire("update", JSON.stringify({ id: "j1", state: "done" }));
    expect(onTerminal).toHaveBeenCalledTimes(1);
    expect(es.closed).toBe(true);
  });

  it("close() closes the EventSource", () => {
    const handle = api.streamJob("j1", () => undefined);
    handle.close();
    expect(MockES.last!.closed).toBe(true);
  });

  it("ignores malformed JSON gracefully", () => {
    const onUpdate = vi.fn();
    api.streamJob("j1", onUpdate);
    MockES.last!.fire("update", "not-json");
    expect(onUpdate).not.toHaveBeenCalled();
  });
});

describe("api.pollJob", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockReset();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("returns when state becomes done", async () => {
    fetchMock
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ id: "j", state: "running", progress_pct: 50 }),
      } as Response)
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ id: "j", state: "done", progress_pct: 100 }),
      } as Response);

    const job = await api.pollJob("j", { intervalMs: 1 });
    expect(job.state).toBe("done");
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("respects abort signal", async () => {
    fetchMock.mockResolvedValue({
      ok: true,
      json: async () => ({ id: "j", state: "running", progress_pct: 10 }),
    } as Response);
    const ctrl = new AbortController();
    ctrl.abort();
    await expect(
      api.pollJob("j", { intervalMs: 1, signal: ctrl.signal }),
    ).rejects.toThrow(/aborted/);
  });

  it("throws after maxDurationMs", async () => {
    fetchMock.mockResolvedValue({
      ok: true,
      json: async () => ({ id: "j", state: "running", progress_pct: 10 }),
    } as Response);
    await expect(
      api.pollJob("j", { intervalMs: 5, maxDurationMs: 10 }),
    ).rejects.toThrow(/timeout/);
  });

  it("calls onUpdate on each tick", async () => {
    fetchMock
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ id: "j", state: "running", progress_pct: 50 }),
      } as Response)
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ id: "j", state: "done", progress_pct: 100 }),
      } as Response);
    const updates: api.Job[] = [];
    await api.pollJob("j", {
      intervalMs: 1,
      onUpdate: (j) => updates.push(j),
    });
    expect(updates).toHaveLength(2);
    expect(updates[0]!.state).toBe("running");
    expect(updates[1]!.state).toBe("done");
  });
});

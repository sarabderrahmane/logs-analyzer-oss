import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";

import {
  UploadAbortedError,
  UploadError,
  uploadFile,
} from "./uploader";

class MockUpload {
  _onprogress: ((e: ProgressEvent) => void) | undefined;
  addEventListener(name: string, cb: (e: ProgressEvent) => void) {
    if (name === "progress") this._onprogress = cb;
  }
}

class MockXHR {
  static instances: MockXHR[] = [];
  upload: MockUpload;
  private _onload?: () => void;
  private _onerror?: () => void;
  private _onabort?: () => void;
  status = 0;
  response: unknown = null;
  responseType = "";
  aborted = false;

  constructor() {
    MockXHR.instances.push(this);
    this.upload = new MockUpload();
  }
  addEventListener(name: string, cb: () => void) {
    if (name === "load") this._onload = cb;
    else if (name === "error") this._onerror = cb;
    else if (name === "abort") this._onabort = cb;
  }
  open() {}
  send() {}
  abort() {
    this.aborted = true;
    this._onabort?.();
  }
  // helpers test
  finishLoad(status: number, response: unknown) {
    this.status = status;
    this.response = response;
    this._onload?.();
  }
  triggerError() {
    this._onerror?.();
  }
}

describe("uploadFile (T-F-07)", () => {
  let originalXHR: typeof globalThis.XMLHttpRequest;

  beforeEach(() => {
    originalXHR = globalThis.XMLHttpRequest;
    MockXHR.instances = [];
    // @ts-expect-error mock
    globalThis.XMLHttpRequest = MockXHR;
  });
  afterEach(() => {
    globalThis.XMLHttpRequest = originalXHR;
  });

  function fakeFile(name = "logs.gz") {
    return new File(["abc"], name);
  }

  it("resolves with response body on 2xx", async () => {
    const promise = uploadFile("/up", fakeFile());
    await Promise.resolve();
    MockXHR.instances[0]!.finishLoad(202, { ok: true });
    await expect(promise).resolves.toEqual({ ok: true });
  });

  it("does NOT retry on 4xx", async () => {
    const promise = uploadFile("/up", fakeFile(), "file", {
      maxAttempts: 3,
      initialBackoffMs: 1,
    });
    await Promise.resolve();
    MockXHR.instances[0]!.finishLoad(422, { detail: "bad" });
    await expect(promise).rejects.toBeInstanceOf(UploadError);
    expect(MockXHR.instances).toHaveLength(1);
  });

  it("retries on 5xx then succeeds", async () => {
    const promise = uploadFile("/up", fakeFile(), "file", {
      maxAttempts: 3,
      initialBackoffMs: 1,
    });
    await Promise.resolve();
    MockXHR.instances[0]!.finishLoad(503, "down");
    // Wait backoff (1ms)
    await new Promise((r) => setTimeout(r, 5));
    MockXHR.instances[1]!.finishLoad(202, { ok: 1 });
    await expect(promise).resolves.toEqual({ ok: 1 });
    expect(MockXHR.instances).toHaveLength(2);
  });

  it("retries on network error", async () => {
    const promise = uploadFile("/up", fakeFile(), "file", {
      maxAttempts: 2,
      initialBackoffMs: 1,
    });
    await Promise.resolve();
    MockXHR.instances[0]!.triggerError();
    await new Promise((r) => setTimeout(r, 5));
    MockXHR.instances[1]!.finishLoad(202, { ok: true });
    await expect(promise).resolves.toEqual({ ok: true });
  });

  it("throws after all retries on persistent 5xx", async () => {
    const promise = uploadFile("/up", fakeFile(), "file", {
      maxAttempts: 2,
      initialBackoffMs: 1,
    });
    await Promise.resolve();
    MockXHR.instances[0]!.finishLoad(500, "x");
    await new Promise((r) => setTimeout(r, 5));
    MockXHR.instances[1]!.finishLoad(503, "y");
    await expect(promise).rejects.toBeInstanceOf(UploadError);
  });

  it("aborts via signal before send", async () => {
    const ctrl = new AbortController();
    ctrl.abort();
    await expect(
      uploadFile("/up", fakeFile(), "file", { signal: ctrl.signal }),
    ).rejects.toBeInstanceOf(UploadAbortedError);
  });

  it("aborts via signal during upload", async () => {
    const ctrl = new AbortController();
    const promise = uploadFile("/up", fakeFile(), "file", {
      signal: ctrl.signal,
    });
    await Promise.resolve();
    ctrl.abort();
    await expect(promise).rejects.toBeInstanceOf(UploadAbortedError);
  });

  it("emits onProgress callbacks", async () => {
    const onProgress = vi.fn();
    const promise = uploadFile("/up", fakeFile(), "file", { onProgress });
    await Promise.resolve();
    const xhr = MockXHR.instances[0]!;
    xhr.upload._onprogress?.({
      loaded: 50,
      total: 100,
      lengthComputable: true,
    } as ProgressEvent);
    expect(onProgress).toHaveBeenCalledWith(50, 100);
    xhr.finishLoad(202, {});
    await promise;
  });
});

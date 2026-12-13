/**
 * Phase 5.3 — Tests uploadFileResumable (chunks, reprise, abort).
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { uploadFileResumable } from "./resumableUploader";
import { UploadAbortedError, UploadError } from "./uploader";

const CHUNK = 8;

function jsonRes(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function state(received: number, status = "pending") {
  return {
    upload_id: "u1",
    received_bytes: received,
    size_bytes: 20,
    status,
    chunk_size: CHUNK,
  };
}

const ACCEPTED = { job_id: "j1", session_id: "s1" };

function makeFile(size = 20): File {
  return new File([new Uint8Array(size)], "big.log");
}

describe("uploadFileResumable", () => {
  const originalFetch = globalThis.fetch;
  beforeEach(() => {
    vi.restoreAllMocks();
  });
  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("découpe en chunks, remonte la progression et complete", async () => {
    const calls: Array<{ url: string; method: string }> = [];
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      calls.push({ url, method });
      if (method === "POST" && url.endsWith("/uploads")) return jsonRes(state(0), 201);
      if (method === "PUT") {
        const offset = Number(new URL(url, "http://x").searchParams.get("offset"));
        const body = init?.body as Blob;
        return jsonRes(state(offset + body.size));
      }
      if (method === "POST" && url.endsWith("/complete")) {
        return jsonRes(ACCEPTED, 202);
      }
      throw new Error(`unexpected ${method} ${url}`);
    }) as typeof fetch;

    const progress: number[] = [];
    const body = await uploadFileResumable("s1", makeFile(20), {
      mode: "replace",
      onProgress: (loaded) => progress.push(loaded),
    });

    expect(body).toEqual(ACCEPTED);
    // 20 octets en chunks de 8 → offsets 8, 16, 20.
    expect(progress).toEqual([8, 16, 20]);
    expect(calls.filter((c) => c.method === "PUT")).toHaveLength(3);
    expect(calls.at(-1)?.url).toMatch(/\/complete$/);
  });

  it("reprend à l'offset serveur après un 409 (chunk rejoué)", async () => {
    let putCount = 0;
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      if (method === "POST" && url.endsWith("/uploads")) return jsonRes(state(0), 201);
      if (method === "PUT") {
        putCount += 1;
        // 1er PUT : réponse "perdue" simulée par un 409 au 2e essai du
        // même offset — ici on renvoie directement 409 : le serveur a
        // en réalité déjà 8 octets.
        if (putCount === 1) return jsonRes({ detail: "offset mismatch" }, 409);
        const offset = Number(new URL(url, "http://x").searchParams.get("offset"));
        const body = init?.body as Blob;
        return jsonRes(state(offset + body.size));
      }
      if (method === "GET") return jsonRes(state(8)); // sonde : offset serveur = 8
      if (method === "POST" && url.endsWith("/complete")) return jsonRes(ACCEPTED, 202);
      throw new Error(`unexpected ${method} ${url}`);
    }) as typeof fetch;

    const body = await uploadFileResumable("s1", makeFile(20), { mode: "append" });
    expect(body).toEqual(ACCEPTED);
    // Après la sonde à 8, il reste 8→16 et 16→20 : 3 PUT au total (dont le 409).
    expect(putCount).toBe(3);
  });

  it("retry avec backoff sur erreur réseau puis aboutit", async () => {
    let failed = false;
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      if (method === "POST" && url.endsWith("/uploads")) return jsonRes(state(0), 201);
      if (method === "PUT") {
        if (!failed) {
          failed = true;
          throw new TypeError("network error");
        }
        const offset = Number(new URL(url, "http://x").searchParams.get("offset"));
        const body = init?.body as Blob;
        return jsonRes(state(offset + body.size));
      }
      if (method === "POST" && url.endsWith("/complete")) return jsonRes(ACCEPTED, 202);
      throw new Error(`unexpected ${method} ${url}`);
    }) as typeof fetch;

    const body = await uploadFileResumable("s1", makeFile(16), {
      mode: "append",
      initialBackoffMs: 1,
    });
    expect(body).toEqual(ACCEPTED);
  });

  it("429 (rate limit) → attend Retry-After puis reprend et aboutit", async () => {
    let throttled = 0;
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      if (method === "POST" && url.endsWith("/uploads")) return jsonRes(state(0), 201);
      if (method === "PUT") {
        // Les 2 premiers PUT sont limités (429 + Retry-After court).
        if (throttled < 2) {
          throttled += 1;
          return new Response(JSON.stringify({ detail: "rate limit" }), {
            status: 429,
            headers: {
              "Content-Type": "application/json",
              // Retry-After entier en secondes ; ~0 pour ne pas ralentir
              // le test (le code borne à 60 s côté haut).
              "Retry-After": "0",
            },
          });
        }
        const offset = Number(new URL(url, "http://x").searchParams.get("offset"));
        const body = init?.body as Blob;
        return jsonRes(state(offset + body.size));
      }
      if (method === "POST" && url.endsWith("/complete")) return jsonRes(ACCEPTED, 202);
      throw new Error(`unexpected ${method} ${url}`);
    }) as typeof fetch;

    const body = await uploadFileResumable("s1", makeFile(16), {
      mode: "append",
      initialBackoffMs: 1,
    });
    expect(body).toEqual(ACCEPTED);
    expect(throttled).toBe(2);
  });

  it("échec client définitif (413) → UploadError sans retry", async () => {
    let puts = 0;
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      if (method === "POST" && url.endsWith("/uploads")) return jsonRes(state(0), 201);
      if (method === "PUT") {
        puts += 1;
        return jsonRes({ detail: "too large" }, 413);
      }
      throw new Error(`unexpected ${method} ${url}`);
    }) as typeof fetch;

    await expect(
      uploadFileResumable("s1", makeFile(16), { mode: "append" }),
    ).rejects.toBeInstanceOf(UploadError);
    expect(puts).toBe(1);
  });

  it("annulation → DELETE best-effort + UploadAbortedError", async () => {
    const controller = new AbortController();
    const deletes: string[] = [];
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      if (method === "POST" && url.endsWith("/uploads")) return jsonRes(state(0), 201);
      if (method === "PUT") {
        controller.abort();
        throw new DOMException("aborted", "AbortError");
      }
      if (method === "DELETE") {
        deletes.push(url);
        return new Response(null, { status: 204 });
      }
      throw new Error(`unexpected ${method} ${url}`);
    }) as typeof fetch;

    await expect(
      uploadFileResumable("s1", makeFile(16), {
        mode: "append",
        signal: controller.signal,
      }),
    ).rejects.toBeInstanceOf(UploadAbortedError);
    expect(deletes).toHaveLength(1);
  });
});

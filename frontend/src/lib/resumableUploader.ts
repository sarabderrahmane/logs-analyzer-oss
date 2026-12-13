/**
 * Phase 5.3 — Uploader résumable par chunks (audit UX, priorité haute).
 *
 * Protocole offset-based du backend (api/uploads_resumable.py) :
 *   POST   /sessions/{id}/uploads             → intent {upload_id, chunk_size}
 *   PUT    /sessions/{id}/uploads/{uid}?offset= → append d'un chunk brut
 *   GET    /sessions/{id}/uploads/{uid}       → sonde de reprise
 *   POST   /sessions/{id}/uploads/{uid}/complete → job d'ingestion (202)
 *   DELETE /sessions/{id}/uploads/{uid}       → annulation propre
 *
 * Contrairement au XHR mono-requête (lib/uploader.ts), une rupture
 * réseau ne coûte que le chunk courant : on re-sonde l'offset serveur
 * et on repart de là. Un 409 sur PUT (chunk rejoué après une réponse
 * perdue) est résolu de la même façon — l'offset serveur fait foi.
 */

import { UploadAbortedError, UploadError } from "@/lib/uploader";

export interface ResumableUploadOptions {
  mode: "replace" | "append" | "dedup";
  timezone?: string;
  responseTimeUnit?: string;
  onProgress?: (loaded: number, total: number) => void;
  signal?: AbortSignal;
  /** Tentatives max PAR chunk (le compteur repart à chaque progrès). */
  maxAttemptsPerChunk?: number;
  initialBackoffMs?: number;
}

interface UploadStateResponse {
  upload_id: string;
  received_bytes: number;
  size_bytes: number;
  status: string;
  chunk_size: number;
}

function delay(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new UploadAbortedError());
      return;
    }
    const id = setTimeout(resolve, ms);
    signal?.addEventListener(
      "abort",
      () => {
        clearTimeout(id);
        reject(new UploadAbortedError());
      },
      { once: true },
    );
  });
}

async function jsonOrNull(res: Response): Promise<unknown> {
  try {
    return await res.json();
  } catch {
    return null;
  }
}

/**
 * Upload résumable d'un fichier. Retourne le payload 202 du /complete
 * (job_id…). Sur annulation, un DELETE best-effort libère le .part
 * côté serveur avant de propager UploadAbortedError.
 */
export async function uploadFileResumable(
  sessionId: string,
  file: File,
  opts: ResumableUploadOptions,
): Promise<unknown> {
  const base = `/api/v1/sessions/${encodeURIComponent(sessionId)}/uploads`;
  const maxAttempts = opts.maxAttemptsPerChunk ?? 4;
  const initialBackoff = opts.initialBackoffMs ?? 500;
  const signal = opts.signal;

  const createRes = await fetch(base, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      file_name: file.name,
      size_bytes: file.size,
      mode: opts.mode,
      ...(opts.timezone ? { timezone: opts.timezone } : {}),
      ...(opts.responseTimeUnit
        ? { response_time_unit: opts.responseTimeUnit }
        : {}),
    }),
    signal,
    cache: "no-store",
  });
  if (!createRes.ok) {
    throw new UploadError(
      `create upload ${createRes.status}`,
      createRes.status,
      await jsonOrNull(createRes),
    );
  }
  const created = (await createRes.json()) as UploadStateResponse;
  const uploadId = created.upload_id;
  const chunkSize = created.chunk_size || 8 * 1024 * 1024;
  const uploadUrl = `${base}/${encodeURIComponent(uploadId)}`;

  const cancelServerSide = () => {
    // Best-effort : libère le .part ; keepalive pour survivre à une
    // navigation. Les erreurs sont ignorées (la purge 24 h ramasse).
    void fetch(uploadUrl, { method: "DELETE", keepalive: true }).catch(
      () => undefined,
    );
  };

  try {
    let offset = created.received_bytes;
    let attempt = 0;
    let rateLimited = 0;
    while (offset < file.size) {
      if (signal?.aborted) throw new UploadAbortedError();
      const chunk = file.slice(offset, offset + chunkSize);
      try {
        const res = await fetch(`${uploadUrl}?offset=${offset}`, {
          method: "PUT",
          headers: { "Content-Type": "application/octet-stream" },
          body: chunk,
          signal,
          cache: "no-store",
        });
        if (res.ok) {
          const state = (await res.json()) as UploadStateResponse;
          offset = state.received_bytes;
          attempt = 0; // du progrès → les compteurs de retries repartent.
          rateLimited = 0;
          opts.onProgress?.(offset, file.size);
          continue;
        }
        if (res.status === 409) {
          // Chunk rejoué (réponse perdue) ou désynchronisation : l'offset
          // serveur fait foi, on re-sonde et on reprend.
          const probe = await fetch(uploadUrl, { signal, cache: "no-store" });
          if (probe.ok) {
            const state = (await probe.json()) as UploadStateResponse;
            if (state.status !== "pending") {
              throw new UploadError(
                `upload ${state.status}`,
                409,
                state,
              );
            }
            offset = state.received_bytes;
            opts.onProgress?.(offset, file.size);
            continue;
          }
          throw new Error(`probe ${probe.status}`);
        }
        if (res.status === 429) {
          // Rate limit : transitoire par définition. On respecte le
          // Retry-After du serveur (borné à 60 s) puis on reprend au même
          // offset — sans consommer le budget de retries réseau. Garde-fou
          // : 30 429 consécutifs (~30 min au pire) → abandon explicite.
          rateLimited += 1;
          if (rateLimited > 30) {
            throw new UploadError(
              "chunk 429 (rate limit persistant)",
              429,
              await jsonOrNull(res),
            );
          }
          const retryAfterS = Number(res.headers.get("Retry-After"));
          const waitMs =
            Number.isFinite(retryAfterS) && retryAfterS > 0
              ? Math.min(retryAfterS, 60) * 1000
              : initialBackoff * 2 ** Math.min(rateLimited, 5);
          await delay(waitMs, signal);
          continue;
        }
        if (res.status >= 400 && res.status < 500) {
          // Erreur client définitive (413 taille, 404 purgé…).
          throw new UploadError(
            `chunk ${res.status}`,
            res.status,
            await jsonOrNull(res),
          );
        }
        throw new Error(`chunk ${res.status}`);
      } catch (err) {
        if (err instanceof UploadAbortedError) throw err;
        if (
          err instanceof DOMException &&
          (err.name === "AbortError" || signal?.aborted)
        ) {
          throw new UploadAbortedError();
        }
        if (err instanceof UploadError) throw err;
        // Transitoire (réseau / 5xx) : backoff puis reprise au dernier
        // offset confirmé par le serveur.
        attempt += 1;
        if (attempt >= maxAttempts) throw err;
        await delay(initialBackoff * 2 ** (attempt - 1), signal);
      }
    }

    const done = await fetch(`${uploadUrl}/complete`, {
      method: "POST",
      signal,
      cache: "no-store",
    });
    if (!done.ok) {
      throw new UploadError(
        `complete ${done.status}`,
        done.status,
        await jsonOrNull(done),
      );
    }
    return await done.json();
  } catch (err) {
    if (
      err instanceof UploadAbortedError ||
      (err instanceof DOMException && err.name === "AbortError")
    ) {
      cancelServerSide();
      throw new UploadAbortedError();
    }
    throw err;
  }
}

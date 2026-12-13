/**
 * T-F-07 — Uploader file POST avec retry et abort.
 *
 * Le backend actuel (api/sessions.py:upload_logs) accepte un upload
 * multipart unique. Pas de chunking. Cette abstraction couvre :
 *
 *   - progress : `xhr.upload.onprogress` (fetch ne supporte pas la
 *                 progress upload côté browser)
 *   - retry    : exponential backoff sur erreurs transitoires (network,
 *                 5xx). Skip les 4xx (erreur client définitive).
 *   - abort    : `AbortController` propre, propagé à xhr.abort().
 *
 * **Roadmap chunking** : quand le backend exposera `POST .../upload/chunk?offset=...`
 * (T-B-XX, non livré en Phase 0), ajouter `Uploader.chunked()` qui
 * découpe en blocs 16 MB et reprend l'upload après échec à partir
 * du dernier offset confirmé.
 */

export interface UploadResult {
  status: number;
  body: unknown;
}

export interface UploadOptions {
  onProgress?: (loaded: number, total: number) => void;
  signal?: AbortSignal;
  /** Nombre maximum de tentatives au total (1 = sans retry). Défaut 3. */
  maxAttempts?: number;
  /** Backoff initial en ms. Défaut 500. Doublé à chaque retry. */
  initialBackoffMs?: number;
}

export class UploadError extends Error {
  constructor(
    message: string,
    public readonly status: number,
    public readonly body: unknown,
  ) {
    super(message);
    this.name = "UploadError";
  }
}

export class UploadAbortedError extends Error {
  constructor() {
    super("upload aborted");
    this.name = "UploadAbortedError";
  }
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

function singleUpload(
  url: string,
  formData: FormData,
  opts: Pick<UploadOptions, "onProgress" | "signal">,
): Promise<UploadResult> {
  return new Promise<UploadResult>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", url);
    xhr.responseType = "json";

    if (opts.onProgress) {
      xhr.upload.addEventListener("progress", (e) => {
        if (e.lengthComputable) opts.onProgress!(e.loaded, e.total);
      });
    }
    xhr.addEventListener("load", () => {
      resolve({ status: xhr.status, body: xhr.response });
    });
    xhr.addEventListener("error", () => {
      reject(new Error("network"));
    });
    xhr.addEventListener("abort", () => {
      reject(new UploadAbortedError());
    });

    // Hook abort signal to xhr
    if (opts.signal) {
      if (opts.signal.aborted) {
        xhr.abort();
        reject(new UploadAbortedError());
        return;
      }
      opts.signal.addEventListener("abort", () => xhr.abort(), { once: true });
    }

    xhr.send(formData);
  });
}

/**
 * Upload un fichier via POST multipart, avec retry sur erreurs
 * transitoires (network / 5xx). Ne retry pas sur 4xx (erreur client).
 *
 * @returns le payload JSON de la réponse 2xx du serveur.
 * @throws UploadError si statut final non 2xx (après retries épuisés)
 * @throws UploadAbortedError si l'utilisateur annule via signal
 */
export async function uploadFile(
  url: string,
  file: File,
  fieldName = "file",
  opts: UploadOptions = {},
): Promise<unknown> {
  const maxAttempts = opts.maxAttempts ?? 3;
  const initialBackoff = opts.initialBackoffMs ?? 500;

  let attempt = 0;
  let lastError: Error | undefined;
  while (attempt < maxAttempts) {
    attempt += 1;
    if (opts.signal?.aborted) throw new UploadAbortedError();

    const fd = new FormData();
    fd.append(fieldName, file);
    try {
      const res = await singleUpload(url, fd, {
        onProgress: opts.onProgress,
        signal: opts.signal,
      });
      if (res.status >= 200 && res.status < 300) {
        return res.body;
      }
      // 4xx → erreur client, pas de retry
      if (res.status >= 400 && res.status < 500) {
        throw new UploadError(
          `upload ${res.status}`,
          res.status,
          res.body,
        );
      }
      // 5xx → retry possible
      lastError = new UploadError(
        `upload ${res.status}`,
        res.status,
        res.body,
      );
    } catch (err) {
      if (err instanceof UploadAbortedError) throw err;
      if (err instanceof UploadError && err.status >= 400 && err.status < 500) {
        throw err;
      }
      lastError = err instanceof Error ? err : new Error(String(err));
    }
    // Si on en est là, on a une erreur transitoire → backoff puis retry,
    // sauf si c'était la dernière tentative.
    if (attempt < maxAttempts) {
      await delay(initialBackoff * 2 ** (attempt - 1), opts.signal);
    }
  }
  throw lastError ?? new Error("upload failed");
}

/**
 * T-F-33 / Phase 5.7 — Encode / decode du QueryState dans le hash URL.
 *
 * Deux formats de hash :
 * - `#s=<id>` (phase 5.7, préféré) : ID court résolu côté serveur via
 *   `GET /sessions/{id}/shared-views/{share_id}` — URL stable et courte,
 *   avec permissions (auth) et expiration.
 * - `#q=<lz>` (T-F-33, legacy/fallback) : QueryState compressé lz-string
 *   dans l'URL. Conservé pour les anciens liens et comme fallback si le
 *   POST de création du lien court échoue (offline).
 */

import {
  compressToEncodedURIComponent,
  decompressFromEncodedURIComponent,
} from "lz-string";

import type { QueryState } from "@/lib/queryBuilder/types";

const HASH_PREFIX = "#q=";
const SHARE_HASH_PREFIX = "#s=";
export const MAX_HASH_LENGTH = 2000;

/** Phase 5.7 — hash court `#s=<share_id>`. */
export function encodeShareHash(shareId: string): string {
  return `${SHARE_HASH_PREFIX}${shareId}`;
}

/** Extrait l'ID de partage d'un hash `#s=...` (null si autre format). */
export function decodeShareIdFromHash(
  hash: string | null | undefined,
): string | null {
  if (!hash) return null;
  let payload = hash;
  if (payload.startsWith("#")) payload = payload.slice(1);
  if (!payload.startsWith("s=")) return null;
  const id = payload.slice(2).trim();
  // token_urlsafe(8) = 11 chars ; on tolère 8-32 pour évolution.
  return /^[A-Za-z0-9_-]{8,32}$/.test(id) ? id : null;
}

export function encodeStateToHash(
  state: QueryState | null | undefined,
): string {
  if (!state) return "";
  try {
    const json = JSON.stringify(state);
    const compressed = compressToEncodedURIComponent(json);
    return `${HASH_PREFIX}${compressed}`;
  } catch {
    return "";
  }
}

export function decodeStateFromHash(
  hash: string | null | undefined,
): QueryState | null {
  if (!hash) return null;
  // Accept "#q=...", "q=...", or just the compressed payload.
  let payload = hash;
  if (payload.startsWith("#")) payload = payload.slice(1);
  if (payload.startsWith("q=")) payload = payload.slice(2);
  if (!payload) return null;
  try {
    const json = decompressFromEncodedURIComponent(payload);
    if (!json) return null;
    const parsed = JSON.parse(json) as unknown;
    if (parsed && typeof parsed === "object" && "groups" in parsed) {
      return parsed as QueryState;
    }
    return null;
  } catch {
    return null;
  }
}

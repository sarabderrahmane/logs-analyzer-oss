/**
 * T-F-27 — Sérialisation `QueryState` ↔ URL search params.
 *
 * Format URL compact (cohabite avec `useFiltersFromUrl` existant) :
 *   ?qb=<base64(JSON(QueryState))>
 *
 * Cette représentation lisible-mais-compacte est volontairement préférée
 * à un encoding par-condition (?f0.field=...&f0.op=...) qui exploserait
 * vite la taille d'URL et serait difficile à versionner.
 *
 * Pour le partage de vue ultra-compact (filtres + colonnes + tri + pin),
 * voir `lib/urlState.ts` (T-F-33) qui utilise lz-string.
 */

import {
  emptyQueryState,
  type QueryState,
} from "./types";

const PARAM_KEY = "qb";

/** Encode un QueryState en chaîne URL-safe base64. */
export function encodeQueryState(state: QueryState): string {
  const json = JSON.stringify(state, (key, value) => {
    // Drop transient UI fields that have meaning only in-memory.
    if (key === "id") return undefined;
    return value;
  });
  if (typeof btoa === "undefined") {
    return Buffer.from(json, "utf-8").toString("base64");
  }
  return btoa(unescape(encodeURIComponent(json)));
}

/** Décode (best-effort, retourne null si malformé). */
export function decodeQueryState(encoded: string): QueryState | null {
  if (!encoded) return null;
  try {
    const json =
      typeof atob === "undefined"
        ? Buffer.from(encoded, "base64").toString("utf-8")
        : decodeURIComponent(escape(atob(encoded)));
    const parsed = JSON.parse(json) as Partial<QueryState>;
    return rehydrateIds(parsed);
  } catch {
    return null;
  }
}

/** Réinjecte des IDs uniques (perdus à la sérialisation). */
function rehydrateIds(raw: Partial<QueryState>): QueryState {
  const base = emptyQueryState();
  let counter = 0;
  const groups = (raw.groups ?? []).map((g) => ({
    id: `g-r-${counter++}`,
    combinator: g.combinator ?? "and",
    conditions: (g.conditions ?? []).map((c) => ({
      id: `c-r-${counter++}`,
      field: c.field,
      operator: c.operator,
      value: c.value,
    })),
  }));
  return {
    ...base,
    ...raw,
    groups: groups.length > 0 ? groups : base.groups,
  } as QueryState;
}

/** Lit un QueryState depuis un URLSearchParams. */
export function readFromSearchParams(
  params: URLSearchParams,
): QueryState | null {
  const encoded = params.get(PARAM_KEY);
  if (!encoded) return null;
  return decodeQueryState(encoded);
}

/** Construit la query-string `?qb=...`. */
export function writeToSearchParams(state: QueryState): string {
  return `${PARAM_KEY}=${encodeQueryState(state)}`;
}

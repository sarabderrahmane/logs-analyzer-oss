/**
 * T-F-15 — Client API typé via openapi-fetch.
 *
 * Source unique de vérité pour les types : `api-types.ts` (généré par
 * `npm run gen:api-types` depuis le `/openapi.json` du backend).
 *
 * Stratégie d'URL :
 * - Côté **client** (browser) : paths relatifs `/api/...`, gérés par le
 *   rewrite Next.js défini dans `next.config.ts`. Aucune env exposée.
 * - Côté **serveur** (RSC, route handlers) : `BACKEND_URL` privée si dispo,
 *   sinon fallback `http://localhost:8990`. Évite un round-trip browser
 *   inutile sur les fetch SSR.
 *
 * Convention :
 *   const { data, error } = await apiClient.GET("/api/v1/sessions/{session_id}/orphans", {
 *     params: { path: { session_id: id }, query: { limit: 50 } }
 *   });
 *
 * `data` est typé strictement à partir du schéma OpenAPI ; aucun `any` ne
 * traverse le wrapper.
 */

import createClient from "openapi-fetch";

import type { paths } from "./api-types";

const SERVER_BASE = process.env.BACKEND_URL ?? "http://localhost:8990";

/**
 * Détecte le contexte d'exécution et retourne le baseUrl adéquat.
 * - Browser → "" : laisse `paths relatifs` passer par le rewrite Next
 * - SSR → backend direct
 */
function resolveBaseUrl(): string {
  if (typeof window === "undefined") {
    return SERVER_BASE;
  }
  // En production browser, `window.location.origin` est l'origine courante
  // (Next sert sur la même origine que le rewrite /api/* → backend).
  // En jsdom (tests), `location.origin` peut être `http://localhost:3000`
  // ou similaire — l'important est qu'on ait une URL absolue parsable.
  try {
    const origin = window.location?.origin;
    if (origin && origin !== "null") return origin;
  } catch {
    // ignore
  }
  return "";
}

/**
 * Client typé prêt à l'emploi. Re-créé à la volée à chaque appel pour
 * laisser `resolveBaseUrl` détecter le bon contexte (Next mélange RSC et
 * Client Components dans le même bundle).
 */
/**
 * Wrapper qui lit `globalThis.fetch` à chaque appel : indispensable pour les
 * tests Vitest qui stubent `fetch` après l'import du module.
 */
const dynamicFetch: typeof fetch = (input, init) =>
  globalThis.fetch(input as Parameters<typeof globalThis.fetch>[0], init);

function makeClient() {
  return createClient<paths>({
    baseUrl: resolveBaseUrl(),
    // `cache: no-store` : on veut toujours la dernière valeur backend.
    // TanStack Query gère le cache au-dessus.
    cache: "no-store",
    fetch: dynamicFetch,
  });
}

export const apiClient = makeClient();

/**
 * Variante pour usage manuel (e.g. en server component avec un fetch
 * custom). Permet d'injecter des options Next-spécifiques (`next.revalidate`).
 */
export function createApiClient(options?: {
  baseUrl?: string;
  headers?: Record<string, string>;
}) {
  return createClient<paths>({
    baseUrl: options?.baseUrl ?? resolveBaseUrl(),
    headers: options?.headers,
    cache: "no-store",
  });
}

/**
 * Helper standardisé : déballe `{ data, error }` en valeur ou throw.
 *
 * TanStack Query attend une promesse qui throw en cas d'erreur ; openapi-fetch
 * retourne plutôt une discriminated union. Ce helper fait le pont.
 */
export async function unwrap<T>(
  result: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  const { data, error, response } = await result;
  if (error || !response.ok) {
    const message =
      typeof error === "string"
        ? error
        : error && typeof error === "object" && "detail" in error
          ? String((error as { detail: unknown }).detail)
          : `HTTP ${response.status}`;
    throw new Error(`API error: ${message}`);
  }
  if (data === undefined) {
    throw new Error(`API returned empty body for ${response.url}`);
  }
  return data;
}

/**
 * Re-exporte les types-clés pour confort d'import depuis les hooks.
 */
export type { paths } from "./api-types";

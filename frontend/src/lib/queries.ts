/**
 * Helpers ``fetch`` partagés pour les hooks React Query.
 *
 * Centralise le pattern "endpoint absent → fallback gracieux" qu'on
 * retrouvait dupliqué dans 20+ hooks. Le pattern original masquait
 * **tous** les non-OK en ``unavailable`` — incluant 401/403/500 — ce
 * qui rendait impossible de diagnostiquer auth vs migration manquante
 * vs panne réelle.
 *
 * Distinction :
 * - **``unavailable: "not_found"``** — 404 explicite : feature absente,
 *   migration meta non appliquée, projet/session orphan. UI affiche un
 *   état dégradé propre.
 * - **``unavailable: "network"``** — fetch a thrown (CORS, timeout,
 *   offline). UI affiche un état dégradé similaire (pas de signal
 *   diagnostique fiable côté client).
 * - **error thrown** — 401, 403, 422, 500, etc. ``useQuery`` la met
 *   dans son ``error`` state et l'UI peut afficher un vrai message
 *   d'erreur pour diagnostiquer auth/validation/panne backend.
 */

import { handleAuthFailure, hasSession } from "./auth";

export interface Unavailable {
  unavailable: true;
  reason: "network" | "not_found";
}

export function isUnavailable<T>(d: T | Unavailable | undefined | null): d is Unavailable {
  return Boolean(d && typeof d === "object" && "unavailable" in d);
}

/**
 * Wrapper ``fetch`` : l'auth est portée par le proxy BFF ``/api/[...path]``
 * (cookie HttpOnly → Bearer, refresh côté serveur). Un 401 qui arrive
 * jusqu'ici est résiduel — session terminée ou restriction RBAC — et on
 * bascule vers le login quand une session existait.
 */
async function _fetchWithAuth(
  url: string,
  init?: RequestInit,
): Promise<Response> {
  const res = await fetch(url, init);
  if (res.status === 401 && hasSession()) {
    handleAuthFailure();
  }
  return res;
}


async function _readErrorDetail(res: Response): Promise<string> {
  let detail: string;
  try {
    detail = await res.text();
  } catch {
    return `${res.status}`;
  }
  try {
    const parsed = JSON.parse(detail) as { detail?: unknown };
    if (parsed && typeof parsed.detail === "string") return parsed.detail;
  } catch {
    // body wasn't JSON; keep raw text
  }
  return detail || `${res.status}`;
}

/**
 * Fetch helper pour les lectures qui doivent dégrader gracieusement
 * sur feature absente. Retourne ``T`` (succès), ``Unavailable``
 * (404/network), ou throw (autres statuts non-OK).
 */
export async function fetchJsonOrUnavailable<T>(
  url: string,
  init?: RequestInit,
): Promise<T | Unavailable> {
  let res: Response;
  try {
    res = await _fetchWithAuth(url, { cache: "no-store", ...init });
  } catch {
    return { unavailable: true, reason: "network" };
  }
  if (res.status === 404) return { unavailable: true, reason: "not_found" };
  if (!res.ok) {
    throw new Error(`${res.status}: ${await _readErrorDetail(res)}`);
  }
  if (res.status === 204) return {} as T;
  return (await res.json()) as T;
}

/**
 * Fetch helper pour les mutations / actions explicites. Tout non-OK
 * throw (pas de fallback gracieux — l'utilisateur a déclenché l'action
 * et doit voir l'erreur).
 */
export async function fetchJsonStrict<T>(
  url: string,
  init?: RequestInit,
): Promise<T> {
  const res = await _fetchWithAuth(url, { cache: "no-store", ...init });
  if (!res.ok) {
    throw new Error(`${res.status}: ${await _readErrorDetail(res)}`);
  }
  if (res.status === 204) return {} as T;
  return (await res.json()) as T;
}

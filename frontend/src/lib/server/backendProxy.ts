/**
 * BFF auth (audit P0.1) — helpers serveur partagés par les route handlers.
 *
 * Modèle : le navigateur ne voit JAMAIS de JWT. Les tokens vivent dans des
 * cookies ``HttpOnly`` posés par ``/api/auth/login`` ; le proxy générique
 * ``/api/v1/[...path]`` relit le cookie access et injecte
 * ``Authorization: Bearer`` vers le backend. Un cookie non-HttpOnly
 * ``la_role`` (rôle seul, non sensible) permet à l'UI de connaître l'état
 * de session sans exposer de token.
 */

import type { NextRequest } from "next/server";
import { NextResponse } from "next/server";

export const ACCESS_COOKIE = "la_access";
export const REFRESH_COOKIE = "la_refresh";
/** Non-HttpOnly : lu par le client pour l'état UI (LogoutButton, rôle). */
export const ROLE_COOKIE = "la_role";

/** TTLs alignés sur les défauts backend (access 60 min, refresh 7 j). */
const ACCESS_MAX_AGE_S = 60 * 60;
const REFRESH_MAX_AGE_S = 7 * 24 * 60 * 60;

export function backendBaseUrl(): string {
  return process.env.BACKEND_URL ?? "http://localhost:8990";
}

function secureCookies(): boolean {
  // Secure exige HTTPS — désactivable pour un déploiement HTTP interne
  // (COOKIE_SECURE=false). Par défaut : secure hors dev.
  const explicit = process.env.COOKIE_SECURE;
  if (explicit != null) return explicit !== "false";
  return process.env.NODE_ENV === "production";
}

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  role?: string;
}

/** Pose les trois cookies de session sur une réponse. */
export function setSessionCookies(res: NextResponse, tokens: TokenPair): void {
  const base = {
    httpOnly: true,
    secure: secureCookies(),
    sameSite: "lax" as const,
    path: "/",
  };
  res.cookies.set(ACCESS_COOKIE, tokens.access_token, {
    ...base,
    maxAge: ACCESS_MAX_AGE_S,
  });
  res.cookies.set(REFRESH_COOKIE, tokens.refresh_token, {
    ...base,
    maxAge: REFRESH_MAX_AGE_S,
  });
  res.cookies.set(ROLE_COOKIE, tokens.role ?? "viewer", {
    ...base,
    httpOnly: false,
    maxAge: REFRESH_MAX_AGE_S,
  });
}

export function clearSessionCookies(res: NextResponse): void {
  for (const name of [ACCESS_COOKIE, REFRESH_COOKIE, ROLE_COOKIE]) {
    res.cookies.set(name, "", { path: "/", maxAge: 0 });
  }
}

/**
 * Rafraîchit la paire de tokens auprès du backend. ``null`` si le refresh
 * est absent/expiré/révoqué — le caller traite comme session terminée.
 */
export async function refreshTokens(refreshToken: string): Promise<TokenPair | null> {
  try {
    const res = await fetch(`${backendBaseUrl()}/api/v1/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refreshToken }),
      cache: "no-store",
    });
    if (!res.ok) return null;
    const body = (await res.json()) as TokenPair;
    if (!body.access_token || !body.refresh_token) return null;
    return body;
  } catch {
    return null;
  }
}

/** Headers hop-by-hop / gérés par fetch — à ne pas forwarder tels quels. */
const STRIP_REQUEST_HEADERS = new Set([
  "host",
  "connection",
  "content-length",
  "transfer-encoding",
  "cookie",
  "accept-encoding",
]);

const STRIP_RESPONSE_HEADERS = new Set([
  "connection",
  "transfer-encoding",
  "content-encoding",
  "content-length",
  "keep-alive",
]);

/**
 * Forward la requête entrante vers le backend avec le Bearer fourni.
 * Streame le body dans les deux sens (uploads 2 Go, SSE, exports).
 */
export async function forwardToBackend(
  req: NextRequest,
  path: string,
  accessToken: string | null,
): Promise<Response> {
  const url = new URL(req.url);
  const target = `${backendBaseUrl()}${path}${url.search}`;

  const headers = new Headers();
  req.headers.forEach((value, key) => {
    if (!STRIP_REQUEST_HEADERS.has(key.toLowerCase())) headers.set(key, value);
  });
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);

  const hasBody = req.method !== "GET" && req.method !== "HEAD";
  return fetch(target, {
    method: req.method,
    headers,
    body: hasBody ? req.body : undefined,
    // Requis par Node fetch (undici) pour streamer un request body.
    // @ts-expect-error duplex absent des types RequestInit standard
    duplex: hasBody ? "half" : undefined,
    cache: "no-store",
    redirect: "manual",
  });
}

/** Recopie une réponse backend vers le client en préservant le streaming. */
export function passthroughResponse(upstream: Response): NextResponse {
  const headers = new Headers();
  upstream.headers.forEach((value, key) => {
    if (!STRIP_RESPONSE_HEADERS.has(key.toLowerCase())) headers.set(key, value);
  });
  return new NextResponse(upstream.body, {
    status: upstream.status,
    headers,
  });
}

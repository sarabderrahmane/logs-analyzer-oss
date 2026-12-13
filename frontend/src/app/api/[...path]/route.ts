/**
 * BFF auth (audit P0.1) — proxy authentifié générique vers le backend.
 *
 * Toutes les requêtes browser ``/api/*`` passent ici (les route handlers
 * du filesystem priment sur les rewrites, et ``/api/auth/*`` — plus
 * spécifique — reste géré par ses propres handlers). Le handler lit le
 * cookie ``HttpOnly`` d'access token et injecte ``Authorization: Bearer``
 * — ce qui authentifie d'un coup les cinq chemins HTTP historiques du
 * frontend (client OpenAPI, fetchJson, XHR upload, EventSource SSE,
 * téléchargements ``<a href>``), tous en same-origin avec cookies.
 * Couvre ``/api/v1/*`` comme les alias legacy ``/api/*``.
 *
 * Sur 401 backend avec un refresh cookie présent : refresh serveur, pose
 * des nouveaux cookies, retry unique de la requête. Les requêtes à body
 * streamé (upload) ne sont pas rejouables — elles repartent en 401 avec
 * les cookies rafraîchis et le client relance (le middleware rafraîchit
 * proactivement pour minimiser ce cas).
 *
 * Les endpoints d'échange de tokens sont bloqués ici : le navigateur ne
 * doit jamais recevoir de JWT. Login/logout passent par ``/api/auth/*``.
 */

import type { NextRequest } from "next/server";
import { NextResponse } from "next/server";

import {
  ACCESS_COOKIE,
  REFRESH_COOKIE,
  clearSessionCookies,
  forwardToBackend,
  passthroughResponse,
  refreshTokens,
  setSessionCookies,
} from "@/lib/server/backendProxy";

/** Uploads 2 Go + SSE longue durée : pas de timeout court. */
export const maxDuration = 3600;
export const dynamic = "force-dynamic";

/** Suffixes backend qui émettent/consomment des tokens bruts (v1 + legacy). */
const TOKEN_ENDPOINT_RE = /^(v1\/)?auth\/(login|refresh|logout)$/;

async function handle(
  req: NextRequest,
  ctx: { params: Promise<{ path: string[] }> },
): Promise<NextResponse> {
  const { path } = await ctx.params;
  const joined = path.join("/");

  if (TOKEN_ENDPOINT_RE.test(joined)) {
    return NextResponse.json(
      {
        code: "use_bff_auth",
        message:
          "Les tokens ne transitent pas par le navigateur. Utiliser /api/auth/login et /api/auth/logout.",
      },
      { status: 404 },
    );
  }

  const backendPath = `/api/${joined}`;
  const access = req.cookies.get(ACCESS_COOKIE)?.value ?? null;

  const upstream = await forwardToBackend(req, backendPath, access);
  if (upstream.status !== 401) {
    return passthroughResponse(upstream);
  }

  // 401 → tentative de refresh via le cookie HttpOnly.
  const refresh = req.cookies.get(REFRESH_COOKIE)?.value;
  if (!refresh) {
    return passthroughResponse(upstream);
  }
  const tokens = await refreshTokens(refresh);
  if (!tokens) {
    const res = passthroughResponse(upstream);
    clearSessionCookies(res);
    return res;
  }

  // Retry unique. Un body déjà streamé n'est pas rejouable — on renvoie
  // le 401 d'origine avec les cookies rafraîchis, le client relance.
  const replayable = req.method === "GET" || req.method === "HEAD";
  if (!replayable) {
    const res = passthroughResponse(upstream);
    setSessionCookies(res, tokens);
    return res;
  }
  const retried = await forwardToBackend(req, backendPath, tokens.access_token);
  const res = passthroughResponse(retried);
  setSessionCookies(res, tokens);
  return res;
}

export {
  handle as DELETE,
  handle as GET,
  handle as HEAD,
  handle as PATCH,
  handle as POST,
  handle as PUT,
};

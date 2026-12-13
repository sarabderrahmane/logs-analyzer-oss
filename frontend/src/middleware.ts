/**
 * BFF auth (audit P0.1) — garde de route + refresh proactif.
 *
 * Actif uniquement quand ``AUTH_REQUIRED=true`` (env du conteneur
 * frontend, aligné sur le backend). En dev sans auth : no-op complet.
 *
 * - Route applicative sans access cookie ni refresh → redirect ``/login``.
 * - Access proche de l'expiration (ou absent) avec un refresh présent →
 *   refresh côté serveur et pose des nouveaux cookies sur la réponse.
 *   C'est CE refresh qui permet aux Server Components (fetchs RSC → 401
 *   impossibles à rattraper en cours de rendu) et aux uploads streamés
 *   (body non rejouable) de repartir avec un access valide.
 * - ``/login`` avec une session valide → redirect ``/sessions``.
 */

import type { NextRequest } from "next/server";
import { NextResponse } from "next/server";

import {
  ACCESS_COOKIE,
  REFRESH_COOKIE,
  clearSessionCookies,
  refreshTokens,
  setSessionCookies,
} from "@/lib/server/backendProxy";

const LOGIN_PATH = "/login";
/** Marge avant expiration de l'access au-delà de laquelle on rafraîchit. */
const REFRESH_MARGIN_S = 120;

function authEnabled(): boolean {
  return process.env.AUTH_REQUIRED === "true";
}

/** Exp (epoch s) du JWT, sans vérification de signature — uniquement pour
 * décider d'un refresh anticipé ; la validation réelle reste au backend. */
function jwtExp(token: string): number | null {
  const parts = token.split(".");
  if (parts.length !== 3) return null;
  try {
    const payload = JSON.parse(
      atob(parts[1].replace(/-/g, "+").replace(/_/g, "/")),
    ) as { exp?: number };
    return typeof payload.exp === "number" ? payload.exp : null;
  } catch {
    return null;
  }
}

function accessNeedsRefresh(access: string | undefined): boolean {
  if (!access) return true;
  const exp = jwtExp(access);
  if (exp == null) return true;
  return exp - Date.now() / 1000 < REFRESH_MARGIN_S;
}

export async function middleware(req: NextRequest): Promise<NextResponse> {
  if (!authEnabled()) return NextResponse.next();

  const access = req.cookies.get(ACCESS_COOKIE)?.value;
  const refresh = req.cookies.get(REFRESH_COOKIE)?.value;
  const isLogin = req.nextUrl.pathname === LOGIN_PATH;

  if (isLogin) {
    // Déjà connecté → pas de re-login.
    if (access && !accessNeedsRefresh(access)) {
      return NextResponse.redirect(new URL("/sessions", req.url));
    }
    return NextResponse.next();
  }

  if (!accessNeedsRefresh(access)) {
    return NextResponse.next();
  }

  if (refresh) {
    const tokens = await refreshTokens(refresh);
    if (tokens) {
      const res = NextResponse.next();
      setSessionCookies(res, tokens);
      return res;
    }
  }

  const res = NextResponse.redirect(new URL(LOGIN_PATH, req.url));
  clearSessionCookies(res);
  return res;
}

export const config = {
  // Tout sauf : les routes API (le proxy gère sa propre auth), les assets
  // Next, et les fichiers statiques publics.
  matcher: ["/((?!api/|_next/|favicon\\.ico|.*\\.(?:svg|png|jpg|ico|webmanifest)).*)"],
};

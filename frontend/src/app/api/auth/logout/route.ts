/**
 * BFF auth (audit P0.1) — logout.
 *
 * Révoque le refresh token côté backend (best-effort : un refresh déjà
 * expiré/révoqué ne doit pas empêcher la déconnexion locale) puis efface
 * les cookies de session.
 */

import type { NextRequest } from "next/server";
import { NextResponse } from "next/server";

import {
  REFRESH_COOKIE,
  backendBaseUrl,
  clearSessionCookies,
} from "@/lib/server/backendProxy";

export const dynamic = "force-dynamic";

export async function POST(req: NextRequest): Promise<NextResponse> {
  const refresh = req.cookies.get(REFRESH_COOKIE)?.value;
  if (refresh) {
    try {
      await fetch(`${backendBaseUrl()}/api/v1/auth/logout`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refresh }),
        cache: "no-store",
      });
    } catch {
      // Best-effort — la déconnexion locale prime.
    }
  }
  const res = NextResponse.json({ ok: true });
  clearSessionCookies(res);
  return res;
}

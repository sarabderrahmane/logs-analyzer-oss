/**
 * BFF auth (audit P0.1) — login.
 *
 * Poste les credentials au backend, puis pose les tokens en cookies
 * ``HttpOnly`` (+ ``la_role`` lisible pour l'état UI). Le body renvoyé au
 * navigateur ne contient JAMAIS de token — uniquement le rôle.
 */

import type { NextRequest } from "next/server";
import { NextResponse } from "next/server";

import {
  backendBaseUrl,
  setSessionCookies,
  type TokenPair,
} from "@/lib/server/backendProxy";

export const dynamic = "force-dynamic";

export async function POST(req: NextRequest): Promise<NextResponse> {
  let credentials: unknown;
  try {
    credentials = await req.json();
  } catch {
    return NextResponse.json(
      { code: "invalid_body", message: "JSON attendu" },
      { status: 422 },
    );
  }

  let upstream: Response;
  try {
    upstream = await fetch(`${backendBaseUrl()}/api/v1/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(credentials),
      cache: "no-store",
    });
  } catch {
    return NextResponse.json(
      { code: "backend_unreachable", message: "Backend injoignable" },
      { status: 502 },
    );
  }

  if (!upstream.ok) {
    // Erreur backend (401 mauvais credentials, 503 non configuré, ...)
    // recopiée telle quelle — le formulaire de login les distingue.
    const body = await upstream.text();
    return new NextResponse(body, {
      status: upstream.status,
      headers: {
        "Content-Type": upstream.headers.get("Content-Type") ?? "application/json",
      },
    });
  }

  const tokens = (await upstream.json()) as TokenPair;
  const res = NextResponse.json({ role: tokens.role ?? "viewer" });
  setSessionCookies(res, tokens);
  return res;
}

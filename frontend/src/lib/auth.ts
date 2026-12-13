/**
 * BFF auth (audit P0.1) — état de session côté client.
 *
 * Les JWT ne transitent plus JAMAIS par le navigateur : ils vivent dans
 * des cookies ``HttpOnly`` posés par les route handlers ``/api/auth/*``
 * et consommés par le proxy ``/api/[...path]`` qui injecte le Bearer.
 * (Ancien modèle : tokens en ``sessionStorage`` + ``withBearer()`` — le
 * client OpenAPI, l'uploader XHR, les EventSource et les exports
 * n'étaient pas couverts.)
 *
 * Côté client, le seul état lisible est le cookie non-HttpOnly
 * ``la_role`` (rôle, non sensible) : présence = session active.
 */

/** Doit rester aligné sur ``lib/server/backendProxy.ts::ROLE_COOKIE``. */
const ROLE_COOKIE = "la_role";

export const LOGIN_PATH = "/login";

function isBrowser(): boolean {
  return typeof window !== "undefined" && typeof document !== "undefined";
}

/** Rôle de la session courante (``admin``/``editor``/``viewer``), ou
 * ``null`` si pas de session. SSR-safe (→ ``null``). */
export function getSessionRole(): string | null {
  if (!isBrowser()) return null;
  const match = document.cookie
    .split("; ")
    .find((c) => c.startsWith(`${ROLE_COOKIE}=`));
  const value = match?.slice(ROLE_COOKIE.length + 1);
  return value ? decodeURIComponent(value) : null;
}

/** True si une session est active (cookie de rôle présent). */
export function hasSession(): boolean {
  return getSessionRole() !== null;
}

export interface LoginResult {
  ok: boolean;
  status: number;
  role?: string;
  message?: string;
}

/** Poste les credentials au BFF. Les cookies sont posés par la réponse. */
export async function login(email: string, password: string): Promise<LoginResult> {
  const res = await fetch("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
    cache: "no-store",
  });
  if (!res.ok) {
    const body = (await res.json().catch(() => ({}))) as {
      message?: string;
      detail?: string | { message?: string };
    };
    const message =
      typeof body.message === "string"
        ? body.message
        : typeof body.detail === "string"
          ? body.detail
          : (body.detail?.message ?? "Erreur inconnue");
    return { ok: false, status: res.status, message };
  }
  const data = (await res.json()) as { role?: string };
  return { ok: true, status: res.status, role: data.role };
}

/** Déconnexion : révoque le refresh côté backend et efface les cookies.
 * ``keepalive`` pour survivre à une navigation immédiate. */
export async function logout(): Promise<void> {
  try {
    await fetch("/api/auth/logout", {
      method: "POST",
      cache: "no-store",
      keepalive: true,
    });
  } catch {
    // Best-effort — la redirection prime.
  }
}

/**
 * Appelé sur 401 résiduel (le proxy BFF a déjà tenté le refresh côté
 * serveur — un 401 qui arrive jusqu'ici signifie session terminée).
 * Redirige vers le login. No-op côté SSR.
 */
export function handleAuthFailure(): void {
  if (!isBrowser()) return;
  // ``window.location`` plutôt que router.push — on est dans un fetch
  // helper, pas dans un composant React, et on veut purger l'état React
  // Query résiduel (mémoire d'auth) en repartant from scratch.
  if (window.location.pathname !== LOGIN_PATH) {
    window.location.assign(LOGIN_PATH);
  }
}

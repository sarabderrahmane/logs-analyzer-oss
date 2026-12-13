/**
 * BFF auth (audit P0.1) — câblage serveur au boot Next.
 *
 * Injecte dans ``lib/api.ts`` le getter d'access token lu depuis le
 * cookie ``HttpOnly`` de la requête en cours (``next/headers``). Les 15+
 * pages RSC qui appellent ``getSession()``/``listSessions()`` récupèrent
 * ainsi un Bearer sans modification — et sans importer ``next/headers``
 * dans un module partagé avec le bundle client (build error Next).
 */

export async function register(): Promise<void> {
  const { setServerAuthTokenGetter } = await import("@/lib/api");
  const { cookies } = await import("next/headers");
  const { ACCESS_COOKIE } = await import("@/lib/server/backendProxy");

  setServerAuthTokenGetter(async () => {
    try {
      return (await cookies()).get(ACCESS_COOKIE)?.value ?? null;
    } catch {
      // Hors contexte requête (build, prerender statique) : pas de cookie.
      return null;
    }
  });
}

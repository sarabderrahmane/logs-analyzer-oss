/**
 * Audit P0.1 e2e — flow auth BFF complet contre un vrai backend, avec
 * ``AUTH_REQUIRED=true`` (fini le contournement qui masquait les défauts).
 *
 * Le backend est démarré par ``playwright.config.ts::webServer`` avec un
 * admin seedé dans ``tests/e2e_serve.py`` (cf. ``e2e/credentials.ts``).
 *
 * Couvre :
 * 1. Route protégée sans session → redirect middleware vers /login.
 * 2. /login affiche le formulaire.
 * 3. Mauvais password → message d'erreur visible, pas de redirect.
 * 4. Login correct → cookies HttpOnly posés (invisibles au JS), cookie
 *    lisible ``la_role``, redirect /sessions.
 * 5. Les cookies authentifient réellement : ``/api/v1/auth/me`` via le
 *    proxy BFF (sans header manuel) → 200.
 * 6. Logout → cookies purgés, redirect /login, ET refresh révoqué côté
 *    serveur (rejouer l'ancien refresh cookie → 401 backend).
 *
 * Ce spec tourne dans le projet Playwright "auth-flow" (sans storageState
 * partagé) — chaque test part d'un contexte vierge.
 */

import { expect, test, type Page } from "@playwright/test";

import { E2E_ADMIN_EMAIL, E2E_ADMIN_PASSWORD } from "./credentials";

const BACKEND_URL = "http://127.0.0.1:8990";

/**
 * Navigue sur /login et attend que React ait *réellement* hydraté la form.
 *
 * Pourquoi pas juste ``page.goto`` :
 * - ``waitUntil: 'load'`` (défaut) reste pendu sur ``next dev`` parce que
 *   l'event ``load`` n'émerge pas tant que HMR garde une connexion ouverte.
 * - ``waitUntil: 'domcontentloaded'`` revient bien, mais avant que React
 *   ait attaché ses event handlers ; un ``click`` arrivé entre-temps fait
 *   submit la form en GET natif (le password se retrouve alors dans l'URL).
 */
async function gotoLoginHydrated(page: Page): Promise<void> {
  await page.goto("/login", { waitUntil: "domcontentloaded" });
  await page.waitForFunction(
    () => {
      const form = document.querySelector("form");
      if (!form) return false;
      return Object.keys(form).some((k) => k.startsWith("__reactProps$"));
    },
    null,
    { timeout: 15_000 },
  );
}

async function loginViaForm(page: Page): Promise<void> {
  await gotoLoginHydrated(page);
  await page.getByLabel("Email").fill(E2E_ADMIN_EMAIL);
  await page.getByLabel("Mot de passe").fill(E2E_ADMIN_PASSWORD);
  await page
    .getByRole("button", { name: /se connecter/i })
    .click({ noWaitAfter: true });
  await page.waitForURL("**/sessions", {
    timeout: 15_000,
    waitUntil: "domcontentloaded",
  });
}

test.describe("/login — BFF auth flow (AUTH_REQUIRED=true)", () => {
  // ``next dev`` recompile les routes à la demande ; en serial on amortit
  // la 1re compile, les suivants tapent dans le cache.
  test.describe.configure({ mode: "serial" });
  test.setTimeout(60_000);

  test.beforeEach(async ({ context }) => {
    // L'onboarding tour pose une modale fullscreen qui intercepte les
    // clics post-login — on la dismiss avant toute navigation.
    await context.addInitScript(() => {
      try {
        window.localStorage.setItem("logs-analyzer.onboarding.dismissed", "1");
      } catch {
        /* localStorage indisponible en SSR / lockdown — ignorer. */
      }
    });
  });

  test("unauthenticated access to /sessions redirects to /login (middleware guard)", async ({
    page,
  }) => {
    await page.goto("/sessions", { waitUntil: "domcontentloaded" });
    await page.waitForURL("**/login", { timeout: 15_000 });
    expect(new URL(page.url()).pathname).toBe("/login");
  });

  test("renders the login form", async ({ page }) => {
    await gotoLoginHydrated(page);
    await expect(
      page.getByRole("heading", { level: 1, name: /logs-analyzer/i }),
    ).toBeVisible();
    await expect(page.getByLabel("Email")).toBeVisible();
    await expect(page.getByLabel("Mot de passe")).toBeVisible();
    await expect(
      page.getByRole("button", { name: /se connecter/i }),
    ).toBeVisible();
  });

  test("rejects wrong password with a visible error", async ({ page }) => {
    await gotoLoginHydrated(page);
    await page.getByLabel("Email").fill(E2E_ADMIN_EMAIL);
    await page.getByLabel("Mot de passe").fill("wrong-password");
    await page
      .getByRole("button", { name: /se connecter/i })
      .click({ noWaitAfter: true });
    await expect(
      page.getByRole("alert").filter({ hasText: /incorrect/i }),
    ).toBeVisible();
    expect(new URL(page.url()).pathname).toBe("/login");
    expect(new URL(page.url()).search).toBe("");
    // Aucun cookie de session posé.
    const cookies = await page.context().cookies();
    expect(cookies.find((c) => c.name === "la_access")).toBeUndefined();
  });

  test("logs in: HttpOnly cookies set, role cookie readable, redirect /sessions", async ({
    page,
  }) => {
    await loginViaForm(page);
    expect(new URL(page.url()).pathname).toBe("/sessions");

    const cookies = await page.context().cookies();
    const access = cookies.find((c) => c.name === "la_access");
    const refresh = cookies.find((c) => c.name === "la_refresh");
    const role = cookies.find((c) => c.name === "la_role");
    expect(access?.httpOnly).toBe(true);
    expect(refresh?.httpOnly).toBe(true);
    expect(role?.value).toBe("admin");

    // Les tokens sont INVISIBLES au JS de la page (HttpOnly) — c'est la
    // propriété de sécurité centrale du BFF.
    const documentCookie = await page.evaluate(() => document.cookie);
    expect(documentCookie).not.toContain("la_access");
    expect(documentCookie).not.toContain("la_refresh");
    expect(documentCookie).toContain("la_role=admin");
    // Et rien en sessionStorage (ancien modèle mort).
    const legacyToken = await page.evaluate(() =>
      sessionStorage.getItem("logs-analyzer.access_token"),
    );
    expect(legacyToken).toBeNull();
  });

  test("session cookies authenticate API calls through the BFF proxy", async ({
    page,
  }) => {
    await loginViaForm(page);
    // Aucun header manuel : le proxy /api/[...path] lit le cookie HttpOnly
    // et injecte le Bearer. Un 200 prouve toute la chaîne.
    const me = await page.evaluate(async () => {
      const res = await fetch("/api/v1/auth/me", { cache: "no-store" });
      return { status: res.status, body: await res.json() };
    });
    expect(me.status).toBe(200);
    expect(me.body.email).toBe(E2E_ADMIN_EMAIL);
    expect(me.body.role).toBe("admin");
  });

  test("logout clears cookies, redirects, and revokes the refresh server-side", async ({
    page,
    request,
  }) => {
    await loginViaForm(page);

    // Capture le refresh cookie AVANT logout pour le rejouer ensuite
    // directement contre le backend (le JS de la page ne peut pas le lire).
    const refreshBefore = (await page.context().cookies()).find(
      (c) => c.name === "la_refresh",
    );
    expect(refreshBefore?.value).toBeTruthy();

    const logoutBtn = page.getByRole("button", { name: /se déconnecter/i });
    await expect(logoutBtn).toBeVisible({ timeout: 10_000 });
    await logoutBtn.click({ noWaitAfter: true });
    await page.waitForURL("**/login", {
      timeout: 10_000,
      waitUntil: "domcontentloaded",
    });

    // Cookies purgés côté navigateur.
    await expect
      .poll(async () =>
        (await page.context().cookies()).some((c) => c.name === "la_access" && c.value),
      )
      .toBe(false);

    // Vraie garantie serveur : l'ancien refresh est révoqué. On poll parce
    // que le POST logout part en ``keepalive`` pendant la navigation.
    await expect
      .poll(
        async () => {
          const res = await request.post(`${BACKEND_URL}/api/v1/auth/refresh`, {
            data: { refresh_token: refreshBefore?.value },
            failOnStatusCode: false,
          });
          return res.status();
        },
        {
          message: "le refresh aurait dû être révoqué côté serveur",
          timeout: 10_000,
          intervals: [200, 400, 800, 1_500],
        },
      )
      .toBe(401);
  });
});

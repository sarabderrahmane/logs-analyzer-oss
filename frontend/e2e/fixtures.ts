import { test as base, expect, type Page } from "@playwright/test";

/**
 * T-F-09 — fixtures Playwright.
 *
 * Fournit `page` avec les routes /api/* mockées par défaut, sauf si
 * un test surcharge explicitement `mockApi: false`.
 *
 * **Limitation SSR** : `page.route()` n'intercepte que les requêtes
 * navigateur. Les pages session detail (/sessions/[id], /crawlobserver,
 * /orphans, /stale, /insights, …) font un ``await getSession(id)``
 * server-side qui appelle ``http://localhost:8990``. Sans backend
 * démarré, ces pages retournent 404 et les specs E2E échouent.
 *
 * Pour les pages **purement client** (action-plan/page.tsx, …) qui
 * délèguent tout à un Client Component, les fixtures suffisent.
 */

interface MockedFixtures {
  mockedSessions: typeof DEFAULT_SESSIONS;
}

const DEFAULT_SESSIONS = [
  {
    id: "11111111-2222-3333-4444-555555555555",
    label: "shop.example.com — avril 2026",
    site_url: "https://shop.example.com",
    status: "processed",
    created_at: "2026-04-15T10:00:00Z",
    updated_at: "2026-04-15T10:30:00Z",
    file_name: "logs.gz",
    window_start: "2026-04-01T00:00:00Z",
    window_end: "2026-04-15T00:00:00Z",
    total_hits: 21930,
    googlebot_hits: 5580,
    ai_bot_hits: 320,
    spoofed_hits: 0,
    error: null,
  },
];

export const test = base.extend<MockedFixtures>({
  mockedSessions: [DEFAULT_SESSIONS, { option: true }],
  page: async ({ page, mockedSessions }, use) => {
    // Onboarding tour ouvre une modal qui intercepte tous les clics —
    // dismiss avant chaque test (cf. lib/onboarding/steps.ts).
    // Idem pour le dialog de consentement télémétrie : overlay fixe en
    // bas à droite qui intercepte les clics sur les éléments proches
    // (cf. TelemetryConsent.tsx).
    await page.addInitScript(() => {
      try {
        window.localStorage.setItem("logs-analyzer.onboarding.dismissed", "1");
        window.localStorage.setItem(
          "logs-analyzer.telemetry.consent",
          "denied",
        );
      } catch {
        // localStorage indispo (ex: page non démarrée) — sans effet.
      }
    });

    await page.route("**/api/v1/sessions**", async (route) => {
      // Mock Page[Session] shape (T-B-18). Le glob `**` couvre aussi
      // les variantes ?page= ?per_page= ?sort= et POST sur la route
      // exacte.
      const isList =
        route.request().method() === "GET" &&
        new URL(route.request().url()).pathname.endsWith("/api/v1/sessions");
      if (isList) {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            items: mockedSessions,
            total: mockedSessions.length,
            page: 1,
            per_page: 50,
            pages: 1,
            has_next: false,
            has_prev: false,
          }),
        });
      } else {
        await route.fallback();
      }
    });

    // Default: stats + analytics endpoints retournent du minimum viable
    await page.route("**/api/v1/sessions/*/stats", async (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: "{}",
      }),
    );
    for (const sub of [
      "bots",
      "waste",
      "timeline",
      "frequency",
      "top-urls",
    ]) {
      await page.route(`**/api/v1/sessions/*/${sub}*`, async (route) =>
        route.fulfill({
          status: 200,
          contentType: "application/json",
          body: sub === "frequency" || sub === "waste" ? "{}" : "[]",
        }),
      );
    }

    // Detail session : renvoie la première session mockée
    await page.route("**/api/v1/sessions/*", async (route) => {
      if (route.request().method() === "GET") {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify(mockedSessions[0]),
        });
      } else {
        await route.fallback();
      }
    });

    await use(page);
  },
});

export { expect };

/**
 * Depuis la refonte « Claude Design », le h1 d'une page de session porte
 * le titre de la SECTION (ex. « Bots & IA »), partagé par plusieurs pages.
 * La page elle-même s'identifie par l'onglet actif (``aria-current="page"``).
 * On vérifie les deux : section affichée ET bon onglet actif.
 */
export async function expectSessionPage(
  page: Page,
  section: string,
  tab?: string,
): Promise<void> {
  await expect(
    page.getByRole("heading", { level: 1, name: section, exact: true }),
  ).toBeVisible();
  if (tab) {
    await expect(
      page
        .getByRole("link", { name: tab, exact: true })
        .and(page.locator('[aria-current="page"]')),
    ).toBeVisible();
  }
}

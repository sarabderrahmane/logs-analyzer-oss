import { expect, test } from "./fixtures";

/**
 * E2E — page Action Plan (livrée avec le batch Botify-like).
 *
 * Couvre :
 *   - rendu de la liste des insights priorisés.
 *   - changement de statut "A faire" → "Resolu" via les boutons → un PUT
 *     part bien sur /api/v1/sessions/{id}/insights/{key}/status.
 */

const SESSION_ID = "11111111-2222-3333-4444-555555555555";

const MOCK_INSIGHTS = {
  total: 2,
  items: [
    {
      id: "ins-1",
      insight_key: "key-1",
      pattern: "desindexation_risk",
      severity: "critical",
      score: 80,
      title: "12 pages risquent la désindexation",
      summary: "Pages non crawlées par Googlebot depuis >130 jours.",
      status: "todo",
      status_note: null,
      evidence: {
        impact: "high",
        effort: "low",
        recommended_actions: [
          "Republier les pages",
          "Ajouter au sitemap prioritaire",
        ],
      },
    },
    {
      id: "ins-2",
      insight_key: "key-2",
      pattern: "crawl_quality_waste",
      severity: "major",
      score: 50,
      title: "Crawl gaspillé sur pages noindex",
      summary: "Googlebot consomme 18% du budget sur des pages noindex.",
      status: "todo",
      status_note: null,
      evidence: {
        impact: "medium",
        effort: "medium",
        recommended_actions: ["Bloquer dans robots.txt"],
      },
    },
  ],
};

test.describe(`/sessions/${SESSION_ID}/action-plan`, () => {
  // Cold compile next dev de la route /action-plan peut atteindre ~60s.
  test.setTimeout(120_000);

  test("liste les insights actionnables priorisés", async ({ page }) => {
    await page.route(`**/api/v1/sessions/*/insights*`, async (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(MOCK_INSIGHTS),
      }),
    );

    await page.goto(`/sessions/${SESSION_ID}/action-plan`, {
      waitUntil: "domcontentloaded",
      timeout: 90_000,
    });

    await expect(
      page.getByText("12 pages risquent la désindexation"),
    ).toBeVisible({ timeout: 30_000 });
    await expect(
      page.getByText("Crawl gaspillé sur pages noindex"),
    ).toBeVisible();
    await expect(page.getByText("Republier les pages").first()).toBeVisible();
  });

  test("l'utilisateur peut passer un insight en 'Resolu'", async ({ page }) => {
    let putSent: { url: string; method: string; body: string } | null = null;

    await page.route(`**/api/v1/sessions/*/insights*`, async (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(MOCK_INSIGHTS),
      }),
    );
    await page.route(
      `**/api/v1/sessions/*/insights/*/status`,
      async (route) => {
        const req = route.request();
        if (req.method() === "PUT") {
          putSent = {
            url: req.url(),
            method: req.method(),
            body: req.postData() ?? "",
          };
          await route.fulfill({
            status: 200,
            contentType: "application/json",
            body: JSON.stringify({
              insight_key: "key-1",
              status: "resolved",
              note: null,
            }),
          });
        } else {
          await route.fallback();
        }
      },
    );

    await page.goto(`/sessions/${SESSION_ID}/action-plan`, {
      waitUntil: "domcontentloaded",
      timeout: 90_000,
    });

    // Cible le bouton "Resolu" de la première carte. STATUS_LABEL.resolved
    // vaut "Resolu" (sans accent dans le source).
    const firstCard = page
      .locator("article")
      .filter({ hasText: "12 pages risquent la désindexation" })
      .first();
    await firstCard
      .getByRole("button", { name: "Resolu" })
      .first()
      .click({ timeout: 30_000 });

    await expect.poll(() => putSent, { timeout: 5_000 }).not.toBeNull();
    expect(putSent!.method).toBe("PUT");
    expect(putSent!.url).toContain("/insights/key-1/status");
    expect(putSent!.body).toContain('"status":"resolved"');
  });
});

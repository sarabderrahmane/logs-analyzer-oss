import { expect, test } from "./fixtures";

/**
 * Phase 6.3 — e2e page /sessions/[id]/data/coverage (complétude des logs).
 */

const SESSION_ID = "11111111-2222-3333-4444-555555555555";

const FIXTURE = {
  window_start: "2026-04-01",
  window_end: "2026-04-10",
  days_expected: 10,
  days_present: 8,
  day_coverage_pct: 80,
  missing_days: ["2026-04-03", "2026-04-07"],
  missing_days_truncated: false,
  partial_days: [
    { date: "2026-04-05", hours_present: 20, missing_hours: [2, 3, 4, 5] },
  ],
  partial_days_truncated: false,
  duplicate_hits: 42,
  duplicate_pct: 1.2,
  duplicate_days: [{ date: "2026-04-06", duplicate_hits: 42 }],
  hosts: [
    {
      host: "www.example.com",
      hits: 9000,
      days_present: 8,
      days_expected: 10,
      first_day: "2026-04-01",
      last_day: "2026-04-10",
    },
  ],
  hosts_truncated: false,
};

test.describe(`/sessions/${SESSION_ID}/data/coverage`, () => {
  test("affiche KPIs, jours manquants et jours partiels", async ({ page }) => {
    await page.route(`**/api/v1/sessions/*/coverage*`, async (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(FIXTURE),
      }),
    );
    await page.goto(`/sessions/${SESSION_ID}/data/coverage`);
    await expect(
      page.getByRole("heading", { level: 1, name: "Complétude des logs" }),
    ).toBeVisible();
    await expect(page.getByText("80 %")).toBeVisible();
    await expect(page.getByText("2026-04-03")).toBeVisible();
    await expect(page.getByText("20/24 h")).toBeVisible();
    // Étape 3 — duplications et couverture par host.
    await expect(page.getByText(/2026-04-06 · \+42/)).toBeVisible();
    await expect(page.getByText("www.example.com")).toBeVisible();
    await expect(page.getByRole("cell", { name: "8/10" })).toBeVisible();
  });

  test("409 → état session sans hits", async ({ page }) => {
    await page.route(`**/api/v1/sessions/*/coverage*`, async (route) =>
      route.fulfill({
        status: 409,
        contentType: "application/json",
        body: JSON.stringify({ detail: "session has no hits yet" }),
      }),
    );
    await page.goto(`/sessions/${SESSION_ID}/data/coverage`);
    await expect(page.getByText(/pas encore de hits ingérés/)).toBeVisible();
  });

  test("la page est accessible depuis la nav Données & confiance", async ({
    page,
  }) => {
    await page.route(`**/api/v1/sessions/*/coverage*`, async (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(FIXTURE),
      }),
    );
    await page.goto(`/sessions/${SESSION_ID}/data/log-manager`);
    const nav = page.getByRole("navigation", { name: "Parcours de la session" });
    await nav
      .getByRole("link", { name: "Complétude des logs" })
      .first()
      .click();
    await expect(page).toHaveURL(new RegExp(`/sessions/${SESSION_ID}/data/coverage$`));
    await expect(
      page.getByRole("heading", { level: 1, name: "Complétude des logs" }),
    ).toBeVisible();
  });
});

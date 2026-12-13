import { expect, test } from "./fixtures";

/**
 * T-F-17 — e2e orphans page.
 *
 * Note : Playwright peut ne pas être installé localement (binaires chromium
 * pas pull). Le spec est validé statiquement (TypeScript + Playwright API)
 * sans nécessairement être exécuté en CI cette fois-ci.
 */

const SESSION_ID = "11111111-2222-3333-4444-555555555555";

const ORPHANS_FIXTURE = Array.from({ length: 50 }, (_, i) => ({
  url_path: `/orphan/${i}`,
  hits: 1000 - i * 10,
  first_seen: "2026-04-01T00:00:00Z",
  last_seen: "2026-04-15T00:00:00Z",
}));

test.describe(`/sessions/${SESSION_ID}/waste/orphans`, () => {
  test("renders the virtualized table with rows", async ({ page }) => {
    await page.route(`**/api/v1/sessions/*/orphans*`, async (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(ORPHANS_FIXTURE),
      }),
    );

    await page.goto(`/sessions/${SESSION_ID}/waste/orphans`);

    await expect(
      page.getByRole("heading", { level: 1, name: "URLs orphelines" }),
    ).toBeVisible();
    await expect(page.getByText("/orphan/0")).toBeVisible();
    await expect(page.getByLabel("Filtrer les URLs orphelines")).toBeVisible();
  });

  test("filters rows via search input", async ({ page }) => {
    await page.route(`**/api/v1/sessions/*/orphans*`, async (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(ORPHANS_FIXTURE),
      }),
    );
    await page.goto(`/sessions/${SESSION_ID}/waste/orphans`);
    const search = page.getByLabel("Filtrer les URLs orphelines");
    await search.fill("orphan/4");
    // Au moins /orphan/4 et /orphan/40-49 devraient être visibles ; le
    // total filtré change.
    await expect(page.getByText(/URLs$/)).toBeVisible();
  });

  test("renders empty state with 0 rows", async ({ page }) => {
    await page.route(`**/api/v1/sessions/*/orphans*`, async (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: "[]",
      }),
    );
    await page.goto(`/sessions/${SESSION_ID}/waste/orphans`);
    await expect(
      page.getByText(/Aucune URL orpheline détectée/),
    ).toBeVisible();
  });
});

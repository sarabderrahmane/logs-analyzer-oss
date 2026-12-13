import { expect, test } from "./fixtures";

/**
 * T-F-44 — e2e insights page.
 */

const SESSION_ID = "11111111-2222-3333-4444-555555555555";

test.describe(`/sessions/${SESSION_ID}/insights`, () => {
  test("renders insights when endpoint responds", async ({ page }) => {
    await page.route(`**/api/v1/sessions/*/insights*`, async (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          total: 1,
          items: [
            {
              id: "x",
              severity: "high",
              pattern: "crawl-waste",
              title: "Test insight",
              summary: "Une anomalie de test.",
            },
          ],
        }),
      }),
    );
    await page.goto(`/sessions/${SESSION_ID}/insights`);
    await expect(
      page.getByRole("heading", { level: 1, name: "Anomalies détectées" }),
    ).toBeVisible();
    await expect(page.getByText("Test insight")).toBeVisible();
  });

  test("renders fallback when endpoint is 404", async ({ page }) => {
    await page.route(`**/api/v1/sessions/*/insights*`, async (route) =>
      route.fulfill({ status: 404, body: "Not Found" }),
    );
    await page.goto(`/sessions/${SESSION_ID}/insights`);
    await expect(
      page.getByText(/disponible dès la livraison Phase 3/),
    ).toBeVisible();
  });
});

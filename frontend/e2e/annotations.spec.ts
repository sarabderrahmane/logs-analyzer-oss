import { expect, test } from "./fixtures";

/**
 * T-F-45 — e2e annotations CRUD page.
 */

const SESSION_ID = "11111111-2222-3333-4444-555555555555";

test.describe(`/sessions/${SESSION_ID}/changes/annotations`, () => {
  test("renders form and existing annotations list", async ({ page }) => {
    await page.route(`**/api/v1/sessions/*/annotations*`, async (route) => {
      if (route.request().method() === "GET") {
        return route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            items: [
              {
                id: "1",
                day: "2026-04-15",
                label: "Sample release",
                kind: "release",
              },
            ],
          }),
        });
      }
      return route.continue();
    });
    await page.goto(`/sessions/${SESSION_ID}/changes/annotations`);
    await expect(
      page.getByRole("heading", { level: 1, name: "Annotations" }),
    ).toBeVisible();
    await expect(page.getByText("Sample release")).toBeVisible();
  });

  test("warns when endpoint is 404", async ({ page }) => {
    await page.route(`**/api/v1/sessions/*/annotations*`, async (route) =>
      route.fulfill({ status: 404, body: "Not Found" }),
    );
    await page.goto(`/sessions/${SESSION_ID}/changes/annotations`);
    await expect(page.getByText(/Backend Phase 3 non livré/)).toBeVisible();
  });
});

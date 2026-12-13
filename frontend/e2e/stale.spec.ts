import { expect, test } from "./fixtures";

const SESSION_ID = "11111111-2222-3333-4444-555555555555";

const STALE_FIXTURE = Array.from({ length: 25 }, (_, i) => ({
  url_path: `/stale/${i}`,
  template: i % 2 === 0 ? "PDP" : "PLP",
  total_hits: 100 - i,
  last_seen: "2026-01-01T00:00:00Z",
  days_since: 30 + i,
}));

test.describe(`/sessions/${SESSION_ID}/neglected/stale`, () => {
  test("renders rows and allows filtering by period", async ({ page }) => {
    await page.route(`**/api/v1/sessions/*/stale*`, async (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(STALE_FIXTURE),
      }),
    );
    await page.goto(`/sessions/${SESSION_ID}/neglected/stale`);
    await expect(
      page.getByRole("heading", { level: 1, name: /URLs stale/i }),
    ).toBeVisible();
    const periodSelect = page.getByLabel("Période minimum sans hit");
    await expect(periodSelect).toBeVisible();
    await periodSelect.selectOption("60");
    await expect(periodSelect).toHaveValue("60");
  });

  test("renders empty state on 0 rows", async ({ page }) => {
    await page.route(`**/api/v1/sessions/*/stale*`, async (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: "[]",
      }),
    );
    await page.goto(`/sessions/${SESSION_ID}/neglected/stale`);
    await expect(page.getByText(/Aucune URL stale/)).toBeVisible();
  });
});

import { expect, test } from "./fixtures";

/**
 * EXT-A — e2e page /sessions/[id]/neglected/desindexation-risk.
 */

const SESSION_ID = "11111111-2222-3333-4444-555555555555";

const FIXTURE = {
  total: 3,
  items: [
    {
      url: "/legacy/old-1",
      last_seen_googlebot: "2025-12-01",
      days_since: 150,
      hits_30d: 0,
      template: "/legacy",
    },
    {
      url: "/legacy/old-2",
      last_seen_googlebot: "2025-11-10",
      days_since: 170,
      hits_30d: 0,
      template: "/legacy",
    },
    {
      url: "/old/page",
      last_seen_googlebot: "2025-10-01",
      days_since: 211,
      hits_30d: 1,
      template: null,
    },
  ],
};

test.describe(`/sessions/${SESSION_ID}/neglected/desindexation-risk`, () => {
  test("renders header and list when data is available", async ({ page }) => {
    await page.route(
      `**/api/v1/sessions/*/desindexation-risk*`,
      async (route) =>
        route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify(FIXTURE),
        }),
    );
    await page.goto(`/sessions/${SESSION_ID}/neglected/desindexation-risk`);
    await expect(
      page.getByRole("heading", {
        level: 1,
        name: "Pages en zone de désindexation",
      }),
    ).toBeVisible();
    await expect(page.getByText("/legacy/old-1")).toBeVisible();
  });

  test("renders graceful fallback when endpoint is 404", async ({ page }) => {
    await page.route(
      `**/api/v1/sessions/*/desindexation-risk*`,
      async (route) => route.fulfill({ status: 404, body: "Not Found" }),
    );
    await page.goto(`/sessions/${SESSION_ID}/neglected/desindexation-risk`);
    await expect(
      page.getByText(/disponible dès la livraison Phase 3 backend/),
    ).toBeVisible();
  });

  test("renders empty state when total = 0", async ({ page }) => {
    await page.route(
      `**/api/v1/sessions/*/desindexation-risk*`,
      async (route) =>
        route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({ total: 0, items: [] }),
        }),
    );
    await page.goto(`/sessions/${SESSION_ID}/neglected/desindexation-risk`);
    await expect(
      page.getByText(/Aucune URL en zone de désindexation/),
    ).toBeVisible();
  });
});

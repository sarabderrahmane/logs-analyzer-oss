import { expect, test } from "./fixtures";

/**
 * T-F-43 — e2e ai-bots page (Phase 3 backend may be unavailable).
 */

const SESSION_ID = "11111111-2222-3333-4444-555555555555";

test.describe(`/sessions/${SESSION_ID}/bots/ai-bots`, () => {
  test("renders 4 tabs and switches between them", async ({ page }) => {
    await page.route(`**/api/v1/sessions/*/ai-bots/*`, async (route) =>
      route.fulfill({ status: 404, body: "Not Found" }),
    );
    await page.goto(`/sessions/${SESSION_ID}/bots/ai-bots`);
    await expect(
      page.getByRole("heading", { level: 1, name: "Crawlers IA" }),
    ).toBeVisible();
    await expect(page.getByRole("tab", { name: "Coverage" })).toBeVisible();
    await expect(page.getByRole("tab", { name: "Compliance" })).toBeVisible();
    await expect(page.getByRole("tab", { name: "Timeline" })).toBeVisible();
    await expect(page.getByRole("tab", { name: "Spoof Radar" })).toBeVisible();
    await page.getByRole("tab", { name: "Compliance" }).click();
    await expect(
      page.getByRole("tab", { name: "Compliance" }),
    ).toHaveAttribute("aria-selected", "true");
  });

  test("renders coverage panel when endpoint is available", async ({ page }) => {
    await page.route(`**/api/v1/sessions/*/ai-bots/coverage*`, async (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          items: [
            { bot: "gptbot", hits: 1200, unique_urls: 80, top_section: "/blog" },
            { bot: "claudebot", hits: 300, unique_urls: 22 },
          ],
        }),
      }),
    );
    await page.goto(`/sessions/${SESSION_ID}/bots/ai-bots`);
    await expect(page.getByText("gptbot")).toBeVisible();
    await expect(page.getByText("claudebot")).toBeVisible();
  });
});

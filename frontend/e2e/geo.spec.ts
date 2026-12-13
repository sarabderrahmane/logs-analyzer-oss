import { expect, test } from "./fixtures";

/**
 * EXT-B — e2e GEO/AEO Score page.
 */

const SESSION_ID = "11111111-2222-3333-4444-555555555555";

const FIXTURE = {
  score: 68,
  breakdown: [
    { bot: "chatgpt-user", hits: 1200, unique_urls: 80, score: 75 },
    { bot: "perplexity-user", hits: 600, unique_urls: 50, score: 60 },
    { bot: "claude-web", hits: 200, unique_urls: 30, score: 45 },
    { bot: "oai-searchbot", hits: 1800, unique_urls: 120, score: 90 },
  ],
  top_urls: [
    {
      url: "/best-seller",
      total_llm_hits: 80,
      by_bot: { "chatgpt-user": 50, "perplexity-user": 30 },
    },
  ],
};

test.describe(`/sessions/${SESSION_ID}/bots/geo`, () => {
  test("renders score donut and breakdown when available", async ({ page }) => {
    await page.route(`**/api/v1/sessions/*/geo-score*`, async (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(FIXTURE),
      }),
    );
    await page.goto(`/sessions/${SESSION_ID}/bots/geo`);
    await expect(
      page.getByRole("heading", { level: 1, name: "Score GEO / AEO" }),
    ).toBeVisible();
    await expect(page.getByText("chatgpt-user")).toBeVisible();
    await expect(page.getByText("/best-seller")).toBeVisible();
  });

  test("renders friendly fallback when endpoint is 404", async ({ page }) => {
    await page.route(`**/api/v1/sessions/*/geo-score*`, async (route) =>
      route.fulfill({ status: 404, body: "Not Found" }),
    );
    await page.goto(`/sessions/${SESSION_ID}/bots/geo`);
    await expect(
      page.getByText(/disponible dès la livraison Phase 3/),
    ).toBeVisible();
  });
});

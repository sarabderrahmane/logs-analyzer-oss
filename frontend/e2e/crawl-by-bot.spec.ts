import { expect, test } from "./fixtures";

/**
 * F5-01 — e2e crawl-by-bot page.
 *
 * Note : Playwright peut ne pas être installé localement (chromium pas pull).
 * Le spec est validé statiquement (TS + Playwright API) sans nécessairement
 * être exécuté en CI cette fois-ci.
 */

const SESSION_ID = "11111111-2222-3333-4444-555555555555";

const days = Array.from({ length: 14 }, (_, i) => {
  const d = new Date(2026, 3, i + 1);
  return d.toISOString().slice(0, 10);
});

const TIMELINE_FIXTURE = {
  points: days.map((day, i) => ({ day, hits: 100 + i * 5 })),
};

test.describe(`/sessions/${SESSION_ID}/bots/crawl-by-bot`, () => {
  test("renders the page header and chart presets", async ({ page }) => {
    // Phase 5 endpoint pas livré → 404 → fallback /timeline
    await page.route(
      "**/api/v1/sessions/*/crawl-by-bot-timeline*",
      async (route) => route.fulfill({ status: 404, body: "" }),
    );
    await page.route("**/api/v1/sessions/*/timeline*", async (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(TIMELINE_FIXTURE),
      }),
    );

    await page.goto(`/sessions/${SESSION_ID}/bots/crawl-by-bot`);

    await expect(
      page.getByRole("heading", {
        level: 1,
        name: "Crawl par bot — analyse temporelle",
      }),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Search engines", exact: true }),
    ).toBeVisible();
    await expect(page.getByRole("button", { name: "Crawlers IA" })).toBeVisible();
  });

  test("can add a custom bot family via input", async ({ page }) => {
    await page.route(
      "**/api/v1/sessions/*/crawl-by-bot-timeline*",
      async (route) => route.fulfill({ status: 404, body: "" }),
    );
    await page.route("**/api/v1/sessions/*/timeline*", async (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(TIMELINE_FIXTURE),
      }),
    );

    await page.goto(`/sessions/${SESSION_ID}/bots/crawl-by-bot`);
    const input = page.getByLabel("Ajouter un bot");
    await input.fill("applebot");
    await page.getByRole("button", { name: "Ajouter" }).click();
    await expect(page.getByText("applebot", { exact: false })).toBeVisible();
  });

  test("uses dedicated Phase 5 endpoint when available", async ({ page }) => {
    await page.route(
      "**/api/v1/sessions/*/crawl-by-bot-timeline*",
      async (route) =>
        route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            series: [
              {
                family: "googlebot",
                label: "Googlebot",
                color_hint: "#3B82F6",
                points: TIMELINE_FIXTURE.points,
              },
              {
                family: "gptbot",
                label: "GPTBot",
                color_hint: "#EC4899",
                points: TIMELINE_FIXTURE.points.map((p) => ({
                  ...p,
                  hits: Math.round(p.hits * 0.3),
                })),
              },
            ],
          }),
        }),
    );

    await page.goto(`/sessions/${SESSION_ID}/bots/crawl-by-bot`);

    // Légende interactive doit afficher les bots reçus
    await expect(
      page.getByRole("checkbox", { name: /Googlebot — visible/i }),
    ).toBeVisible();
    await expect(
      page.getByRole("checkbox", { name: /GPTBot — visible/i }),
    ).toBeVisible();
  });
});

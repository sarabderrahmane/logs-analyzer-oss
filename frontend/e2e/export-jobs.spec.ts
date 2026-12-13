import { expect, test } from "./fixtures";

/**
 * E2E — panneau "Exports lourds" (jobs async).
 *
 * Lazy-loaded via LazyOnVisible (IntersectionObserver) sur la page session
 * detail. On scroll jusqu'au panneau, on vérifie qu'il liste les jobs
 * récents et que le bouton de retry POST le bon endpoint.
 *
 * Dépend du webServer backend (cf. playwright.config.ts) pour le SSR-fetch
 * de la session.
 */

const SESSION_ID = "11111111-2222-3333-4444-555555555555";

const MOCK_JOBS = {
  total: 2,
  page: 1,
  per_page: 50,
  pages: 1,
  has_next: false,
  has_prev: false,
  items: [
    {
      id: "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee",
      session_id: SESSION_ID,
      kind: "export",
      state: "done",
      progress_pct: 100,
      file_name: "top-urls.csv",
      file_path: "/data/exports/aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee.csv",
      hits_processed: 5000,
      error: null,
      created_at: "2026-05-09T08:00:00Z",
      updated_at: "2026-05-09T08:01:30Z",
    },
    {
      id: "11112222-3333-4444-8555-666677778888",
      session_id: SESSION_ID,
      kind: "export",
      state: "failed",
      progress_pct: 0,
      file_name: "by-template.xlsx",
      file_path: null,
      hits_processed: 0,
      error: "spec missing",
      created_at: "2026-05-09T07:00:00Z",
      updated_at: "2026-05-09T07:00:30Z",
    },
  ],
};

test.describe(`/sessions/${SESSION_ID} export jobs panel`, () => {
  test.setTimeout(120_000);

  test("affiche les exports recents et permet le retry d'un job failed", async ({
    page,
  }) => {
    let retryCalled = false;

    await page.route(`**/api/v1/jobs?**`, async (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(MOCK_JOBS),
      }),
    );
    await page.route(
      `**/api/v1/sessions/*/exports/*/retry`,
      async (route) => {
        if (route.request().method() === "POST") {
          retryCalled = true;
          const retryId = "99998888-7777-4666-8555-444433332222";
          await route.fulfill({
            status: 202,
            contentType: "application/json",
            body: JSON.stringify({
              job_id: retryId,
              session_id: SESSION_ID,
              resource: "by-template",
              format: "xlsx",
              file_name: "by-template.xlsx",
              poll_url: `/api/v1/jobs/${retryId}`,
              stream_url: `/api/v1/jobs/${retryId}/stream`,
              download_url: `/api/v1/sessions/${SESSION_ID}/exports/${retryId}/download`,
            }),
          });
        } else {
          await route.fallback();
        }
      },
    );

    await page.goto(`/sessions/${SESSION_ID}`, {
      waitUntil: "domcontentloaded",
      timeout: 90_000,
    });

    // Le panneau est en LazyOnVisible — scroll au heading "Exports longs"
    // pour déclencher l'IntersectionObserver et instancier le composant.
    await page
      .getByRole("heading", { level: 2, name: "Exports longs" })
      .scrollIntoViewIfNeeded({ timeout: 30_000 });

    await expect(page.getByText("top-urls.csv")).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText("by-template.xlsx")).toBeVisible();

    const failedRow = page
      .locator("li")
      .filter({ hasText: "by-template.xlsx" });
    await failedRow
      .getByRole("button")
      .filter({ hasText: /relanc|retry/i })
      .first()
      .click();

    await expect.poll(() => retryCalled, { timeout: 5_000 }).toBe(true);
  });
});

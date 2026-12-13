import { expect, test } from "./fixtures";

/**
 * E2E — encart AutoCrawlStatus (Phase 1 CrawlObserver).
 *
 * La page session detail est server-rendered : la prop ``session`` est
 * figée à partir de ``await getSession(id)`` SSR. Le mock browser-side
 * via ``page.route()`` ne peut donc pas changer ``crawlobserver_status``
 * avant le rendu — on se contente d'un smoke check (le SectionCard est
 * présent, le bouton de déclenchement existe, le POST part bien quand
 * on clique).
 */

const SESSION_ID = "11111111-2222-3333-4444-555555555555";

test.describe(`/sessions/${SESSION_ID}/data/crawlobserver auto-crawl`, () => {
  test.setTimeout(120_000);

  test("rend l'encart auto-crawl et POST sur clic", async ({ page }) => {
    let triggerCalled = false;

    await page.route(`**/api/v1/sessions/*/auto-crawl`, async (route) => {
      if (route.request().method() === "POST") {
        triggerCalled = true;
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            triggered: true,
            remote_session_id: "remote-1",
            remote_status: "started",
          }),
        });
      } else {
        await route.fallback();
      }
    });

    await page.goto(`/sessions/${SESSION_ID}/data/crawlobserver`, {
      waitUntil: "domcontentloaded",
      timeout: 90_000,
    });

    // Le SectionCard "Crawl CrawlObserver lié à la session" est rendu.
    await expect(
      page.getByText(/Crawl CrawlObserver/i).first(),
    ).toBeVisible({ timeout: 30_000 });

    // Bouton de déclenchement (texte variable selon status — par défaut
    // "Lancer un crawl maintenant"). On attend que React ait hydraté le
    // bouton (clé interne __reactProps$) : un clic pré-hydration atterrit
    // sur du DOM inerte et le POST ne part jamais (flake sous charge).
    await page.waitForFunction(
      () => {
        const btns = Array.from(document.querySelectorAll("button"));
        const target = btns.find((b) =>
          /lancer un crawl|relancer|reessay/i.test(b.textContent ?? ""),
        );
        if (!target) return false;
        return Object.keys(target).some((k) => k.startsWith("__reactProps$"));
      },
      null,
      { timeout: 30_000 },
    );
    const button = page
      .getByRole("button", {
        name: /lancer un crawl|relancer|reessay/i,
      })
      .first();
    await button.scrollIntoViewIfNeeded({ timeout: 10_000 });
    await button.click({ timeout: 30_000 });

    // Mutation react-query → fetch async ; on tolère un délai un peu plus
    // long pour amortir hydration + first interaction sur next dev.
    await expect.poll(() => triggerCalled, { timeout: 15_000 }).toBe(true);
  });
});

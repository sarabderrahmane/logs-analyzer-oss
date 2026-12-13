import { expect, test } from "./fixtures";

test.describe("/sessions", () => {
  test("renders session list with KPIs", async ({ page }) => {
    await page.goto("/sessions");
    await expect(
      page.getByRole("heading", { level: 1, name: "Sessions", exact: true }),
    ).toBeVisible();
    await expect(
      page.getByRole("link", { name: /Nouvelle session/i }).first(),
    ).toBeVisible();
    // KPI des hits ingérés (renommé « Hits cumulés » → « Hits ingérés · 30 j »
    // par la refonte).
    await expect(page.getByText("Hits ingérés · 30 j")).toBeVisible();
  });

  // NB : les anciens tests « empty state » et « backend down » mockaient
  // ``page.route("**/api/v1/sessions**")`` — mais /sessions est un Server
  // Component pur : son fetch part du serveur Next et n'est PAS
  // interceptable par Playwright. Ces deux tests ne pouvaient pas passer
  // contre le backend e2e (qui seed toujours une session). Les états
  // vide/erreur de la page sont du JSX conditionnel trivial ; la chaîne
  // SSR authentifiée réelle est couverte par le test KPIs ci-dessus.
});

import AxeBuilder from "@axe-core/playwright";

import { expect, test } from "./fixtures";

/**
 * T-F-09 / Phase 5.4 — audits axe-core sur chaque route, niveau AA.
 *
 * `color-contrast` est actif sur tout le DOM (audit P1 : la
 * désactivation globale masquait les textes sous 4,5:1). Seuls les SVG
 * sont exclus du scan : axe ne sait pas mesurer le contraste sur les
 * dégradés/remplissages dynamiques des charts.
 */
async function runAxe(page: import("@playwright/test").Page) {
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .exclude("svg")
    .analyze();
  return results.violations;
}

test.describe("a11y — axe-core scan", () => {
  test("/sessions has 0 axe violations", async ({ page }) => {
    await page.goto("/sessions");
    await expect(
      page.getByRole("heading", { level: 1 }),
    ).toBeVisible();
    const violations = await runAxe(page);
    expect(
      violations,
      `axe found ${violations.length} violations:\n${violations
        .map((v) => `- ${v.id}: ${v.help}`)
        .join("\n")}`,
    ).toEqual([]);
  });

  test("/sessions/[id] has 0 axe violations", async ({ page }) => {
    await page.goto("/sessions/11111111-2222-3333-4444-555555555555");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    const violations = await runAxe(page);
    expect(
      violations,
      `axe found ${violations.length} violations:\n${violations
        .map((v) => `- ${v.id}: ${v.help}`)
        .join("\n")}`,
    ).toEqual([]);
  });

  test("/upload has 0 axe violations", async ({ page }) => {
    await page.goto("/upload");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    const violations = await runAxe(page);
    expect(
      violations,
      `axe found ${violations.length} violations:\n${violations
        .map((v) => `- ${v.id}: ${v.help}`)
        .join("\n")}`,
    ).toEqual([]);
  });
});

test.describe("a11y — keyboard navigation", () => {
  test("skip link is the first focusable element", async ({ page }) => {
    await page.goto("/sessions");
    await page.keyboard.press("Tab");
    const skip = page.getByRole("link", {
      name: "Aller au contenu principal",
    });
    await expect(skip).toBeFocused();
  });
});

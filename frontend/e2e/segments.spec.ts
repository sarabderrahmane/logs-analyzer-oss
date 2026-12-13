import { expect, test } from "./fixtures";

/**
 * Phase 6.1 — segments nommés : enregistrement depuis le picker,
 * application et suppression. Le backend e2e est réel : le CRUD
 * /segments est exercé de bout en bout (fixtures ne mockent que le
 * listing sessions ; le reste passe en fallback réseau).
 */

const SESSION_ID = "11111111-2222-3333-4444-555555555555";

// Les trois tests créent/suppriment des segments sur la MÊME session
// seedée : en parallèle ils polluent mutuellement le picker (strict
// mode sur les boutons Supprimer, listes changeantes). Sérialisé.
test.describe.configure({ mode: "serial" });

test.describe("segments nommés (picker de session)", () => {
  test("enregistre, applique puis supprime un segment nommé", async ({
    page,
  }) => {
    const name = `Blog e2e ${Date.now()}`;
    // Un filtre actif dans l'URL = segment courant non enregistré.
    await page.goto(`/sessions/${SESSION_ID}?section=blog`);
    await expect(page.getByText("section blog").first()).toBeVisible();

    await page
      .getByRole("button", { name: /Enregistrer ce segment/ })
      .click();
    await page.getByLabel("Nom du segment").fill(name);
    await page
      .getByLabel("Portee du segment")
      .selectOption("session");
    await page.getByRole("button", { name: "Enregistrer", exact: true }).click();

    // Phase 6.1 étape 3 — application par référence pure : l'URL ne
    // porte que segment_id, le backend résout à chaque requête.
    await page.waitForURL(/segment_id=/, { timeout: 15_000 });
    // Le picker liste le segment (optgroup "Segments nommes").
    await expect(
      page.getByRole("combobox", { name: "Segment sauvegarde" }),
    ).toContainText(name);

    // Suppression en deux clics (pas de confirm() bloquant).
    await page.getByRole("button", { name: "Supprimer" }).click();
    await page
      .getByRole("button", { name: "Confirmer la suppression ?" })
      .click();
    await page.waitForURL(new RegExp(`/sessions/${SESSION_ID}$`), {
      timeout: 15_000,
    });
  });

  test("gère un segment : renommage, révisions, restauration, suppression", async ({
    page,
  }) => {
    const name = `Gestion e2e ${Date.now()}`;
    // Création directe via l'API (les cookies du storageState suivent).
    const created = await page.request.post(
      `/api/v1/sessions/${SESSION_ID}/segments`,
      { data: { name, scope: "session", params: { section: "produit" } } },
    );
    expect(created.ok()).toBeTruthy();

    await page.goto(`/sessions/${SESSION_ID}/tools/segments`);
    const row = page.locator("li").filter({ hasText: name }).first();
    await expect(row).toBeVisible();
    await expect(row).toContainText("v1");

    // Renommage → v2 (l'état v1 est snapshotté). NB : en mode édition le
    // nom devient la VALEUR d'un input — hasText ne matche plus la ligne,
    // on cible donc l'input par son aria-label au niveau page.
    await row.getByRole("button", { name: "Renommer" }).click();
    const renameInput = page.getByLabel(`Nouveau nom pour ${name}`);
    await renameInput.fill(`${name} bis`);
    await page.getByRole("button", { name: "OK" }).click();
    const renamed = page.locator("li").filter({ hasText: `${name} bis` }).first();
    await expect(renamed).toContainText("v2");

    // Révisions : v1 listée, restauration → v3.
    await renamed.getByRole("button", { name: "Révisions" }).click();
    await expect(renamed.getByText("v1", { exact: true })).toBeVisible();
    await renamed
      .getByRole("button", { name: "Restaurer ces paramètres" })
      .first()
      .click();
    await expect(
      page.locator("li").filter({ hasText: `${name} bis` }).first(),
    ).toContainText("v3");

    // Suppression en deux clics.
    const finalRow = page.locator("li").filter({ hasText: `${name} bis` }).first();
    await finalRow.getByRole("button", { name: "Supprimer" }).click();
    await finalRow.getByRole("button", { name: "Confirmer ?" }).click();
    await expect(
      page.locator("li").filter({ hasText: `${name} bis` }),
    ).toHaveCount(0);
  });

  test("filtre par métrique externe puis sauvegarde en segment nommé", async ({
    page,
  }) => {
    // Phase 6.2 étape 2 — le croisement complet : importer une métrique
    // métier, filtrer la session avec, sauvegarder le filtre en segment.
    const csv = "url,marge_e2e\n/riche,80\n/pauvre,3\n";
    const imported = await page.request.post(
      `/api/v1/sessions/${SESSION_ID}/metrics/import`,
      {
        multipart: {
          file: {
            name: "marges.csv",
            mimeType: "text/csv",
            buffer: Buffer.from(csv, "utf-8"),
          },
        },
      },
    );
    expect(imported.ok()).toBeTruthy();

    await page.goto(`/sessions/${SESSION_ID}`);
    // Le contrôle métrique se charge paresseusement : on force via focus.
    await page.getByRole("combobox", { name: "Segment sauvegarde" }).focus();
    await page.getByRole("button", { name: "+ Métrique" }).click();
    await page
      .getByRole("combobox", { name: "Métrique externe" })
      .selectOption("marge_e2e");
    await page.getByLabel("Valeur du filtre métrique").fill("50");
    await page.getByRole("button", { name: "Appliquer", exact: true }).click();

    await page.waitForURL(/metric_filter=/, { timeout: 15_000 });
    await expect(page.getByText("marge_e2e>=50").first()).toBeVisible();

    // Le filtre métrique se sauvegarde comme n'importe quel segment.
    const segName = `Marge 50+ ${Date.now()}`;
    await page.getByRole("button", { name: /Enregistrer ce segment/ }).click();
    await page.getByLabel("Nom du segment").fill(segName);
    await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
    await page.waitForURL(/segment_id=/, { timeout: 15_000 });

    // Nettoyage : suppression du segment + de la métrique.
    await page.getByRole("button", { name: "Supprimer" }).click();
    await page
      .getByRole("button", { name: "Confirmer la suppression ?" })
      .click();
    await page.waitForURL(new RegExp(`/sessions/${SESSION_ID}$`), {
      timeout: 15_000,
    });
    const cleanup = await page.request.delete(
      `/api/v1/sessions/${SESSION_ID}/metrics/marge_e2e`,
    );
    expect(cleanup.status()).toBe(204);
  });
});

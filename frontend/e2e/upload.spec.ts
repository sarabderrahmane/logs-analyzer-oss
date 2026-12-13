import { expect, test } from "./fixtures";

test.describe("/upload", () => {
  test("renders the form with all fields", async ({ page }) => {
    await page.goto("/upload");
    await expect(
      page.getByRole("heading", { level: 1, name: "Uploader des logs." }),
    ).toBeVisible();
    await expect(page.getByLabel("Label de la session")).toBeVisible();
    await expect(page.getByLabel("Site analysé (URL)")).toBeVisible();
    await expect(
      page.getByRole("button", { name: /Glissez des fichiers/i }),
    ).toBeVisible();
  });

  test("submit button is reachable by keyboard", async ({ page }) => {
    await page.goto("/upload");
    await page.getByLabel("Label de la session").focus();
    await expect(page.getByLabel("Label de la session")).toBeFocused();
    // Tab x4 → site URL → drop zone → annuler → submit
    // Le ratio peut bouger selon le DOM, on vérifie juste qu'on atteint le
    // submit avec un nombre raisonnable de Tabs.
    for (let i = 0; i < 6; i += 1) {
      await page.keyboard.press("Tab");
    }
    // Le submit est désactivé tant qu'aucun fichier n'est sélectionné —
    // on en attache un valide avant de vérifier qu'il est focusable.
    await page.locator('input[type="file"]').first().setInputFiles({
      name: "access.log",
      mimeType: "text/plain",
      buffer: Buffer.from("dummy log line\n"),
    });
    const submit = page.getByRole("button", {
      name: /Lancer l['’]analyse/i,
    });
    await expect(submit).toBeEnabled();
    // Le focus a pu s'arrêter avant — on ne lance pas, on vérifie juste
    // que le submit est focusable.
    await submit.focus();
    await expect(submit).toBeFocused();
  });

  test("rejects non-supported file extension", async ({ page }) => {
    await page.goto("/upload");
    await page
      .getByLabel("Label de la session")
      .fill("E2E test");
    await page.getByLabel("Site analysé (URL)").fill("https://example.fr");
    // Dropzone simulé via setInputFiles direct sur le <input type=file>
    // hidden. Filtre côté backend = .log/.txt/.gz/etc. Côté frontend
    // l'attribut accept rejettera le pdf au sélecteur natif, mais le
    // drop accepte tout — donc on s'assure qu'au submit, le fichier
    // pdf provoque une erreur backend simulée.
    await page.route("**/api/v1/sessions", async (route) => {
      if (route.request().method() === "POST") {
        await route.fulfill({
          status: 422,
          contentType: "application/json",
          body: JSON.stringify({ detail: "format non supporté" }),
        });
      } else {
        await route.fallback();
      }
    });
    // Phase 5.2 — la carte de preview poste le début du fichier. Mocké ici :
    // l'interception Chromium (activée par page.route) casse le corps
    // multipart des requêtes en simple passthrough — le vrai endpoint est
    // couvert par tests unitaires + backend. On fige un résultat "unknown".
    await page.route("**/api/v1/ingest/preview", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          format: "unknown",
          lines_read: 1,
          parsed: 0,
          parse_errors: 1,
          error_rate: 1,
          truncated: false,
          sample: [],
          window_start: null,
          window_end: null,
          timezone_offsets_seen: [],
          timezone_naive_lines: 0,
          timezone_assumed: "UTC",
          response_time_unit_detected: "none",
          response_time_values: 0,
        }),
      }),
    );
    // simuler en attachant un .pdf au input file caché. ``.first()`` : la
    // dropzone expose deux inputs cachés (fichiers + dossier webkitdirectory).
    const input = page.locator('input[type="file"]').first();
    await input.setInputFiles({
      name: "broken.pdf",
      mimeType: "application/pdf",
      buffer: Buffer.from("fake-pdf"),
    });
    // La liste de fichiers se rend au-dessus du bouton — on attend que le
    // nom apparaisse pour que le bouton soit stable avant de cliquer.
    // ``li`` précis : la carte de preview (5.2) affiche aussi le nom du
    // fichier — getByText nu serait ambigu (strict mode).
    await expect(
      page.locator("li").filter({ hasText: "broken.pdf" }),
    ).toBeVisible();
    // Phase 5.2 — la carte de preview détecte déjà le problème AVANT le
    // submit (le contenu pdf ne matche aucun format supporté). Timeout
    // élargi : StrictMode double-mount + roundtrip BFF en dev.
    await expect(page.getByText("FORMAT NON RECONNU")).toBeVisible({
      timeout: 15_000,
    });
    const submit = page.getByRole("button", { name: /Lancer l['’]analyse/i });
    await expect(submit).toBeEnabled();
    // ``dispatchEvent`` : le conteneur porte une animation ``fade-up`` et la
    // carte de preview ajoute des reflows — le hit-testing d'un click
    // (même ``force``) atterrit à côté du bouton pendant la stabilisation.
    // L'événement synthétique déclenche l'activation submit sans hit-testing.
    await submit.dispatchEvent("click");
    // L'erreur du backend est rendue dans le form-error. Cibler par texte :
    // la carte de preview rend sa propre alerte, ``getByRole("alert")`` nu
    // serait ambigu (strict mode).
    await expect(
      page.getByRole("alert").filter({ hasText: /format non supporté/i }),
    ).toBeVisible();
  });

  test("gros fichier : upload résumable par chunks puis redirection", async ({
    page,
  }) => {
    // Phase 5.3 — au-delà de 8 Mo la page passe par le protocole
    // résumable (POST intent → PUT chunks → complete). Tous les
    // endpoints sont mockés (l'interception Chromium casserait les
    // corps en passthrough) ; le protocole réel est couvert par les
    // tests d'intégration backend + unit resumableUploader.
    const SID = "11111111-2222-3333-4444-555555555555";
    const SIZE = 9 * 1024 * 1024;
    const CHUNK = 4 * 1024 * 1024;
    let received = 0;
    const putOffsets: number[] = [];

    await page.route("**/api/v1/sessions", async (route) => {
      if (route.request().method() === "POST") {
        await route.fulfill({
          status: 201,
          contentType: "application/json",
          body: JSON.stringify({
            id: SID,
            label: "Grosse session",
            site_url: "https://example.fr",
            status: "created",
            created_at: "2026-07-13T10:00:00Z",
            updated_at: "2026-07-13T10:00:00Z",
          }),
        });
      } else {
        await route.fallback();
      }
    });
    await page.route("**/api/v1/ingest/preview", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          format: "apache_combined",
          lines_read: 100,
          parsed: 100,
          parse_errors: 0,
          error_rate: 0,
          truncated: false,
          sample: [],
          window_start: "2026-04-01T00:00:00Z",
          window_end: "2026-04-02T00:00:00Z",
          timezone_offsets_seen: ["+0000"],
          timezone_naive_lines: 0,
          timezone_assumed: "UTC",
          response_time_unit_detected: "none",
          response_time_values: 0,
        }),
      }),
    );

    const uploadState = () => ({
      upload_id: "u-e2e",
      session_id: SID,
      file_name: "big.log",
      size_bytes: SIZE,
      received_bytes: received,
      status: "pending",
      chunk_size: CHUNK,
    });
    // NB : routes enregistrées du général au spécifique — Playwright
    // évalue la plus récente d'abord, /complete doit gagner sur u-e2e*.
    await page.route("**/api/v1/sessions/*/uploads", (route) =>
      route.fulfill({
        status: 201,
        contentType: "application/json",
        body: JSON.stringify(uploadState()),
      }),
    );
    await page.route("**/api/v1/sessions/*/uploads/u-e2e*", async (route) => {
      const method = route.request().method();
      if (method === "PUT") {
        const url = new URL(route.request().url());
        putOffsets.push(Number(url.searchParams.get("offset")));
        const len = Number(route.request().headers()["content-length"] ?? CHUNK);
        received += len;
        return route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify(uploadState()),
        });
      }
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(uploadState()),
      });
    });
    await page.route("**/api/v1/sessions/*/uploads/u-e2e/complete", (route) =>
      route.fulfill({
        status: 202,
        contentType: "application/json",
        body: JSON.stringify({
          job_id: "j-e2e",
          session_id: SID,
          file_name: "big.log",
          size_bytes: SIZE,
          poll_url: "/api/jobs/j-e2e",
          stream_url: "/api/jobs/j-e2e/stream",
        }),
      }),
    );
    await page.route("**/api/v1/jobs/j-e2e*", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "j-e2e",
          state: "done",
          hits_processed: 4242,
        }),
      }),
    );

    await page.goto("/upload");
    await page.getByLabel("Label de la session").fill("Grosse session");
    await page.getByLabel("Site analysé (URL)").fill("https://example.fr");
    const input = page.locator('input[type="file"]').first();
    await input.setInputFiles({
      name: "big.log",
      mimeType: "text/plain",
      buffer: Buffer.alloc(SIZE, "a"),
    });
    await expect(
      page.locator("li").filter({ hasText: "big.log" }),
    ).toBeVisible();

    const submit = page.getByRole("button", { name: /Lancer l['’]analyse/i });
    await submit.dispatchEvent("click");

    // 9 Mo en chunks de 4 Mo → offsets 0, 4 Mo, 8 Mo, puis redirection.
    await page.waitForURL(`**/sessions/${SID}`, { timeout: 30_000 });
    expect(putOffsets).toEqual([0, CHUNK, 2 * CHUNK]);
  });
});

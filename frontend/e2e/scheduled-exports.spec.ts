import { expect, test } from "./fixtures";

/**
 * E2E — page /sessions/{id}/tools/scheduled-exports.
 *
 * Vérifie le cycle complet visible par l'utilisateur :
 *   1. La page charge et affiche la liste des schedules existants.
 *   2. Le bouton "Nouvel export planifié" ouvre le form.
 *   3. La création POST le bon endpoint avec un payload conforme à la
 *      whitelist backend (cf services/export_scheduler.py:validate_params).
 *   4. Toggle enabled → PATCH partiel.
 *   5. État dégradé propre quand le backend retourne 404 (migration meta
 *      absente) vs 500 (vraie erreur — surfacée en error state).
 */

const SESSION_ID = "11111111-2222-3333-4444-555555555555";

const NOW = "2026-05-12T10:00:00Z";

interface MockSchedule {
  id: string;
  session_id: string;
  cron: string;
  resource: "top-urls" | "by-template" | "orphans" | "stale" | "sample-hits";
  fmt: "csv" | "xlsx" | "json" | "parquet";
  params: Record<string, unknown>;
  enabled: boolean;
  last_run_at: string | null;
  last_job_id: string | null;
  next_run_at: string | null;
  created_at: string;
  updated_at: string;
}

const EXISTING_SCHEDULE: MockSchedule = {
  id: "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee",
  session_id: SESSION_ID,
  cron: "0 6 * * *",
  resource: "top-urls",
  fmt: "csv",
  params: { bot_family: "googlebot", limit: 1000 },
  enabled: true,
  last_run_at: null,
  last_job_id: null,
  next_run_at: "2026-05-13T06:00:00Z",
  created_at: NOW,
  updated_at: NOW,
};

test.describe(`/sessions/${SESSION_ID}/tools/scheduled-exports`, () => {
  test.setTimeout(120_000);

  test("affiche la liste, crée un schedule, toggle enabled", async ({
    page,
  }) => {
    let schedules = [EXISTING_SCHEDULE];
    let createPayload: Record<string, unknown> | null = null;
    let patchedEnabled: boolean | null = null;

    await page.route(
      `**/api/v1/sessions/*/export-schedules`,
      async (route) => {
        const method = route.request().method();
        if (method === "GET") {
          return route.fulfill({
            status: 200,
            contentType: "application/json",
            body: JSON.stringify(schedules),
          });
        }
        if (method === "POST") {
          createPayload = JSON.parse(
            route.request().postData() ?? "{}",
          ) as Record<string, unknown>;
          const created = {
            ...EXISTING_SCHEDULE,
            id: "bbbbbbbb-cccc-4ddd-8eee-ffffffffffff",
            cron: (createPayload.cron as string) ?? EXISTING_SCHEDULE.cron,
            resource:
              (createPayload.resource as typeof EXISTING_SCHEDULE.resource) ??
              EXISTING_SCHEDULE.resource,
            fmt:
              (createPayload.fmt as typeof EXISTING_SCHEDULE.fmt) ??
              EXISTING_SCHEDULE.fmt,
            params:
              (createPayload.params as Record<string, unknown>) ??
              EXISTING_SCHEDULE.params,
            enabled:
              (createPayload.enabled as boolean | undefined) ?? true,
          };
          schedules = [created, ...schedules];
          return route.fulfill({
            status: 201,
            contentType: "application/json",
            body: JSON.stringify(created),
          });
        }
        return route.fallback();
      },
    );

    await page.route(
      `**/api/v1/sessions/*/export-schedules/*`,
      async (route) => {
        if (route.request().method() === "PATCH") {
          const body = JSON.parse(route.request().postData() ?? "{}") as {
            enabled?: boolean;
          };
          if (typeof body.enabled === "boolean") {
            patchedEnabled = body.enabled;
            const url = new URL(route.request().url());
            const id = url.pathname.split("/").pop()!;
            schedules = schedules.map((s) =>
              s.id === id ? { ...s, enabled: body.enabled! } : s,
            );
          }
          return route.fulfill({
            status: 200,
            contentType: "application/json",
            body: JSON.stringify(schedules[0]),
          });
        }
        return route.fallback();
      },
    );

    await page.goto(`/sessions/${SESSION_ID}/tools/scheduled-exports`, {
      waitUntil: "domcontentloaded",
      timeout: 90_000,
    });

    // Heading rendu immédiatement par le SC.
    await expect(
      page.getByRole("heading", { level: 1, name: "Exports planifiés" }),
    ).toBeVisible();

    // Schedule existant visible.
    await expect(page.getByText("0 6 * * *").first()).toBeVisible({
      timeout: 15_000,
    });
    await expect(page.getByText("Top URLs crawlées").first()).toBeVisible();

    // Ouvre le form de création et POSTe.
    await page
      .getByRole("button", { name: "Nouvel export planifié" })
      .click();

    await page.getByRole("button", { name: "Créer" }).click();

    await expect
      .poll(() => createPayload, { timeout: 5_000 })
      .not.toBeNull();
    const payload = createPayload as unknown as Record<string, unknown>;
    expect(payload).toMatchObject({
      resource: "top-urls",
      fmt: "csv",
      enabled: true,
    });
    expect(payload.cron).toMatch(/^\S+\s+\S+\s+\S+\s+\S+\s+\S+$/);
    expect(payload.params).toMatchObject({ bot_family: "googlebot" });

    // Toggle enabled sur le schedule existant.
    const existingRow = page
      .locator("div")
      .filter({ hasText: "0 6 * * *" })
      .first();
    await existingRow
      .getByRole("button", { name: /Désactiver|Activer/ })
      .first()
      .click();
    await expect
      .poll(() => patchedEnabled, { timeout: 5_000 })
      .toBe(false);
  });

  test("404 → état dégradé not_found", async ({ page }) => {
    await page.route(
      `**/api/v1/sessions/*/export-schedules`,
      async (route) =>
        route.fulfill({ status: 404, body: '{"detail":"not found"}' }),
    );

    await page.goto(`/sessions/${SESSION_ID}/tools/scheduled-exports`, {
      waitUntil: "domcontentloaded",
      timeout: 90_000,
    });

    await expect(
      page.getByText(/migration meta probablement non appliquée/),
    ).toBeVisible({ timeout: 15_000 });
  });

  test("500 → error state distinct du unavailable", async ({ page }) => {
    await page.route(
      `**/api/v1/sessions/*/export-schedules`,
      async (route) =>
        route.fulfill({
          status: 500,
          contentType: "application/json",
          body: '{"detail":"db connection failed"}',
        }),
    );

    await page.goto(`/sessions/${SESSION_ID}/tools/scheduled-exports`, {
      waitUntil: "domcontentloaded",
      timeout: 90_000,
    });

    await expect(page.getByText(/Erreur backend/)).toBeVisible({
      timeout: 15_000,
    });
    await expect(page.getByText(/db connection failed/)).toBeVisible();
  });
});

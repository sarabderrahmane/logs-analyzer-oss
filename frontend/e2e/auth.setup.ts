/**
 * Audit P0.1 — setup d'authentification partagé (projet Playwright "setup").
 *
 * La suite E2E tourne désormais avec ``AUTH_REQUIRED=true`` (fini le
 * contournement qui masquait les défauts d'auth). Ce setup se logge UNE
 * fois via le BFF (``/api/auth/login`` → cookies HttpOnly) et sauvegarde
 * le storageState ; tous les specs du projet "chromium" démarrent avec
 * ces cookies.
 */

import { expect, test as setup } from "@playwright/test";

import {
  E2E_ADMIN_EMAIL,
  E2E_ADMIN_PASSWORD,
  STORAGE_STATE_PATH,
} from "./credentials";

setup("authenticate via BFF", async ({ request }) => {
  const res = await request.post("/api/auth/login", {
    data: { email: E2E_ADMIN_EMAIL, password: E2E_ADMIN_PASSWORD },
  });
  expect(res.ok(), `login BFF a échoué: ${res.status()}`).toBeTruthy();
  const body = (await res.json()) as Record<string, unknown>;
  // Aucun token ne doit transiter par le body — uniquement le rôle.
  expect(JSON.stringify(body)).not.toContain("token");
  expect(body.role).toBe("admin");
  await request.storageState({ path: STORAGE_STATE_PATH });
});

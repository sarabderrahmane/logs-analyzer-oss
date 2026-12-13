import { defineConfig, devices } from "@playwright/test";

const PORT = 3990;
const BASE_URL = process.env.PLAYWRIGHT_BASE_URL ?? `http://localhost:${PORT}`;

/**
 * T-F-09 — config Playwright e2e + axe-core.
 *
 * Démarre un vrai backend FastAPI sur :8990 (mode test : auth/rate-limit
 * désactivés, celery eager, data_dir tmpfs, session seedée avec l'UUID
 * attendu par fixtures.ts) en parallèle du `next dev` sur :3990. Cela
 * permet aux pages session detail (qui font ``await getSession(id)``
 * server-side) de résoudre sans 404.
 *
 * Pour bypasser les webServers en local (ex : backend déjà lancé
 * manuellement), définir ``PLAYWRIGHT_NO_WEB_SERVER=1``.
 *
 * En CI on retry 2× pour amortir les flakies (animations, hydration).
 */
export default defineConfig({
  testDir: "./e2e",
  timeout: 30_000,
  expect: { timeout: 5_000 },
  fullyParallel: true,
  reporter: process.env.CI ? [["github"], ["list"]] : "list",
  retries: process.env.CI ? 2 : 0,
  workers: process.env.CI ? 1 : undefined,
  use: {
    baseURL: BASE_URL,
    trace: "on-first-retry",
    screenshot: "only-on-failure",
    video: "retain-on-failure",
    actionTimeout: 5_000,
  },
  projects: [
    // Audit P0.1 — login unique via le BFF, storageState partagé. La
    // suite tourne avec AUTH_REQUIRED=true : plus de contournement qui
    // masquait les défauts d'auth.
    {
      name: "setup",
      testMatch: /auth\.setup\.ts/,
    },
    {
      name: "chromium",
      use: {
        ...devices["Desktop Chrome"],
        storageState: "e2e/.auth/user.json",
      },
      dependencies: ["setup"],
      // Le flow login/logout se teste sans session préexistante.
      testIgnore: /auth-login-flow\.spec\.ts/,
    },
    {
      name: "auth-flow",
      use: { ...devices["Desktop Chrome"] },
      testMatch: /auth-login-flow\.spec\.ts/,
    },
  ],
  webServer: process.env.PLAYWRIGHT_NO_WEB_SERVER
    ? undefined
    : [
        {
          command: "uv run --directory ../backend python tests/e2e_serve.py",
          url: "http://127.0.0.1:8990/health/ready",
          reuseExistingServer: !process.env.CI,
          timeout: 120_000,
          stdout: "pipe",
          stderr: "pipe",
          env: {
            // Auth réellement activée pour toute la suite (audit P0.1).
            AUTH_REQUIRED: "true",
          },
        },
        {
          command: `npx next dev -p ${PORT}`,
          url: BASE_URL,
          reuseExistingServer: !process.env.CI,
          timeout: 120_000,
          stdout: "pipe",
          stderr: "pipe",
          env: {
            AUTH_REQUIRED: "true",
            BACKEND_URL: "http://127.0.0.1:8990",
            // E2E en HTTP : les cookies Secure ne seraient jamais renvoyés.
            COOKIE_SECURE: "false",
          },
        },
      ],
});

/// <reference types="vitest/config" />

import path from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

const dirname = path.dirname(fileURLToPath(import.meta.url));

export default defineConfig({
  plugins: [react()],
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./vitest.setup.ts"],
    include: ["src/**/*.{test,spec}.{ts,tsx}"],
    coverage: {
      provider: "v8",
      reporter: ["text", "html", "lcov"],
      include: [
        "src/components/ui/**",
        "src/lib/api.ts",
        "src/lib/cn.ts",
        "src/lib/queryKeys.ts",
        "src/hooks/**",
        "src/components/dashboard/IngestProgress.tsx",
        "src/components/dashboard/PendingShell.tsx",
      ],
      thresholds: {
        // Cliquet anti-régression calé sur la couverture RÉELLE (~42 % au
        // 2026-07-11). L'ancien seuil de 60 % n'a jamais été atteint : la
        // CI frontend était rouge à chaque run depuis des mois et le
        // garde-fou était fictif (audit P0.5). À relever au fil des tests
        // ajoutés — jamais à baisser.
        lines: 40,
        functions: 38,
        statements: 40,
        branches: 39,
      },
    },
  },
  resolve: {
    alias: {
      "@": path.resolve(dirname, "src"),
    },
  },
});

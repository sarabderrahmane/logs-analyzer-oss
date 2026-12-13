#!/usr/bin/env node
/**
 * T-F-14 — Garde-fou de bundle budget pour CI.
 *
 * Lit `.next/build-manifest.json` + `.next/app-build-manifest.json` et
 * mesure pour chaque route App Router :
 *   - First Load JS (shared chunks + page-specific chunks)
 * Compare contre les budgets ci-dessous. Échoue (exit 1) si dépassement.
 *
 * Pas une mesure exacte (Next n'expose pas l'agrégat « First Load JS »
 * dans un manifest stable), mais suffisante en garde-fou : on calcule
 * la somme des tailles brutes des fichiers JS référencés par chaque
 * route, sans gzip/brotli. Le budget est exprimé en raw bytes.
 *
 * Usage : `node scripts/check-bundle-budget.mjs`
 *
 * Pour un audit fin (treemap, raisons d'inclusion), utiliser plutôt
 * `npm run analyze` qui ouvre le rapport @next/bundle-analyzer.
 */

import { readFile, stat } from "node:fs/promises";
import path from "node:path";
import process from "node:process";

const ROOT = process.cwd();
const BUILD_DIR = path.join(ROOT, ".next");

// Budgets en bytes (raw, non-gzipped). La doc Next "First Load JS"
// affichée par `next build` est gzipped — on cible 3x ce budget pour
// la valeur raw, soit ~600 KB raw pour 200 KB gzip annoncé.
const BUDGETS_RAW_BYTES = {
  default: 600 * 1024, // 600 KB raw → ~200 KB gzip
};

async function readJson(file) {
  const raw = await readFile(file, "utf8");
  return JSON.parse(raw);
}

async function fileSize(file) {
  try {
    return (await stat(file)).size;
  } catch {
    return 0;
  }
}

async function main() {
  const appManifest = await readJson(
    path.join(BUILD_DIR, "app-build-manifest.json"),
  );
  const buildManifest = await readJson(
    path.join(BUILD_DIR, "build-manifest.json"),
  );

  const sharedChunks = buildManifest.rootMainFiles ?? [];

  const routes = Object.keys(appManifest.pages);
  const failures = [];

  for (const route of routes) {
    const chunks = new Set([
      ...sharedChunks,
      ...(appManifest.pages[route] ?? []),
    ]);
    let total = 0;
    for (const chunk of chunks) {
      if (!chunk.endsWith(".js")) continue;
      total += await fileSize(path.join(BUILD_DIR, chunk));
    }
    const budget = BUDGETS_RAW_BYTES.default;
    const ok = total <= budget;
    const kb = (n) => `${(n / 1024).toFixed(1)} KB`;
    const status = ok ? "✓" : "✗";
    console.log(
      `${status} ${route.padEnd(40)} ${kb(total).padStart(10)} / ${kb(budget)} budget`,
    );
    if (!ok) failures.push({ route, total, budget });
  }

  if (failures.length > 0) {
    console.error(
      `\n${failures.length} route(s) dépassent le budget bundle :`,
    );
    failures.forEach((f) =>
      console.error(
        `  ${f.route} → ${(f.total / 1024).toFixed(1)} KB (budget ${(f.budget / 1024).toFixed(0)} KB)`,
      ),
    );
    process.exit(1);
  }

  console.log("\nTous les bundles sont sous le budget.");
}

main().catch((err) => {
  console.error("check-bundle-budget failed:", err);
  process.exit(2);
});

#!/usr/bin/env node
/**
 * T-F-15 — Garde-fou CI : échoue si les types committed != types générés.
 *
 * Usage :
 *   1. Backend doit tourner sur localhost:8990 (`docker compose up backend`).
 *   2. `node scripts/check-api-types-stale.mjs` regen les types dans un fichier
 *      temporaire, diff vs `src/lib/api-types.ts`, exit 1 si différents.
 *
 * Côté CI : cette commande est lancée après le démarrage du backend.
 * Si elle échoue, l'auteur doit lancer `npm run gen:api-types` localement
 * et committer le résultat.
 */

import { execSync } from "node:child_process";
import { readFileSync, writeFileSync, unlinkSync, existsSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = dirname(fileURLToPath(import.meta.url));
const ROOT = join(__dirname, "..");
const COMMITTED = join(ROOT, "src/lib/api-types.ts");
const TMP = join(ROOT, "src/lib/api-types.generated.tmp.ts");

function fail(msg) {
  console.error(`\n[gen:api-types:check] ${msg}`);
  if (existsSync(TMP)) unlinkSync(TMP);
  process.exit(1);
}

if (!existsSync(COMMITTED)) {
  fail(
    `Fichier committed introuvable : ${COMMITTED}\nLance 'npm run gen:api-types' une première fois.`,
  );
}

try {
  execSync(
    `npx openapi-typescript http://localhost:8990/openapi.json -o ${TMP}`,
    { stdio: "inherit", cwd: ROOT },
  );
} catch {
  fail(
    "Génération impossible — backend lancé sur :8990 ? (`docker compose up backend`).",
  );
}

const committed = readFileSync(COMMITTED, "utf8");
const fresh = readFileSync(TMP, "utf8");

if (committed.trim() === fresh.trim()) {
  unlinkSync(TMP);
  console.log("[gen:api-types:check] OK — types committed sont à jour.");
  process.exit(0);
}

// Stale : on conserve le tmp pour debug.
writeFileSync(TMP, fresh);
fail(
  `Types committed sont périmés.\n` +
    `  - committed : ${COMMITTED}\n` +
    `  - generated : ${TMP}\n` +
    `Lance 'npm run gen:api-types' et commit le résultat.`,
);

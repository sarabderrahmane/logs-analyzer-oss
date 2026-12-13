#!/usr/bin/env bash
# Smoke test de la stack production (audit P0.1) — à lancer depuis la racine.
#
# Démarre docker-compose.prod.yml avec AUTH_REQUIRED=true et des secrets
# jetables, puis déroule le parcours critique VIA LE FRONTEND (donc à
# travers le proxy BFF qui injecte le Bearer depuis les cookies HttpOnly) :
#   login → session cookies → création de session → upload d'un log →
#   attente du job → stats non vides → export CSV → logout.
#
# Usage :
#   ./scripts/smoke_prod.sh            # build + up + smoke + down
#   KEEP_UP=1 ./scripts/smoke_prod.sh  # laisse la stack up après le smoke
set -euo pipefail

cd "$(dirname "$0")/.."

COMPOSE="docker compose -f docker-compose.prod.yml"
FRONTEND="http://localhost:${FRONTEND_PORT:-3000}"
# Fichiers de travail relatifs au repo : le curl natif Windows (Git Bash)
# ne résout pas les chemins /tmp/... dans -F file=@ et -o.
WORK_DIR=".smoke_tmp"
mkdir -p "$WORK_DIR"
JAR="$WORK_DIR/cookies.txt"
SMOKE_PW="smoke-password-1"
PY="$(command -v python3 || command -v python)"

cleanup() {
  if [ "${KEEP_UP:-0}" != "1" ]; then
    rm -rf "$WORK_DIR"
    $COMPOSE down -v --remove-orphans >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT

echo "==> Génération des secrets jetables"
export JWT_SECRET
JWT_SECRET="$("$PY" -c 'import secrets; print(secrets.token_urlsafe(48))')"
export ADMIN_EMAIL="smoke@example.com"
# Placeholder pour passer l'interpolation ``:?`` du compose pendant le
# build et le run de hash — remplacé par le vrai hash juste après.
export ADMIN_PASSWORD_ARGON2="placeholder-pre-hash"
# Smoke en HTTP localhost : sans ça les cookies Secure ne seraient pas
# renvoyés par curl et le parcours échouerait artificiellement.
export COOKIE_SECURE="false"

echo "==> Build des images"
$COMPOSE build --quiet backend frontend

echo "==> Hash du mot de passe admin (argon2, via l'image backend)"
ADMIN_PASSWORD_ARGON2="$($COMPOSE run --rm --no-deps -T backend \
  python -m logs_analyzer.services.auth_service hash "$SMOKE_PW" | tr -d '\r\n')"
[ -n "$ADMIN_PASSWORD_ARGON2" ] || { echo "FAIL: hash argon2 vide"; exit 1; }

echo "==> Démarrage de la stack"
$COMPOSE up -d

echo "==> Attente frontend + backend prêts"
for i in $(seq 1 60); do
  if curl -fsS -o /dev/null "$FRONTEND/login"; then break; fi
  [ "$i" = 60 ] && { echo "FAIL: frontend jamais prêt"; $COMPOSE logs --tail 50; exit 1; }
  sleep 2
done

echo "==> 1. Route protégée sans cookie → doit être refusée (401/redirect)"
code=$(curl -s -o /dev/null -w '%{http_code}' "$FRONTEND/api/v1/sessions")
[ "$code" = "401" ] || { echo "FAIL: attendu 401 sans cookie, reçu $code"; exit 1; }

echo "==> 2. Login via BFF → cookies HttpOnly"
login_body=$(curl -fsS -c "$JAR" -H 'Content-Type: application/json' \
  -d "{\"email\":\"$ADMIN_EMAIL\",\"password\":\"$SMOKE_PW\"}" \
  "$FRONTEND/api/auth/login")
echo "$login_body" | grep -q '"role"' || { echo "FAIL: login sans rôle: $login_body"; exit 1; }
if echo "$login_body" | grep -q token; then
  echo "FAIL: le body de login contient un token (doit rester en cookie HttpOnly)"; exit 1
fi
grep -q "la_access" "$JAR" || { echo "FAIL: cookie la_access absent"; exit 1; }

echo "==> 3. Création de session"
sid=$(curl -fsS -b "$JAR" -H 'Content-Type: application/json' \
  -d '{"label":"smoke","site_url":"https://smoke.example.com"}' \
  "$FRONTEND/api/v1/sessions" | "$PY" -c 'import json,sys; print(json.load(sys.stdin)["id"])')
[ -n "$sid" ] || { echo "FAIL: pas d'id de session"; exit 1; }

echo "==> 4. Upload d'un log Apache minimal"
printf '%s\n' \
  '66.249.66.1 - - [10/Jul/2026:12:00:00 +0000] "GET /page-a HTTP/1.1" 200 1234 "-" "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"' \
  '66.249.66.1 - - [10/Jul/2026:12:00:01 +0000] "GET /page-b HTTP/1.1" 200 1234 "-" "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"' \
  > "$WORK_DIR/smoke.log"
job=$(curl -fsS -b "$JAR" -F "file=@$WORK_DIR/smoke.log;type=text/plain" \
  "$FRONTEND/api/v1/sessions/$sid/upload" \
  | "$PY" -c 'import json,sys; print(json.load(sys.stdin)["job_id"])')
[ -n "$job" ] || { echo "FAIL: pas de job_id"; exit 1; }

echo "==> 5. Attente du job d'ingestion"
for i in $(seq 1 60); do
  state=$(curl -fsS -b "$JAR" "$FRONTEND/api/v1/jobs/$job" \
    | "$PY" -c 'import json,sys; print(json.load(sys.stdin)["state"])')
  [ "$state" = "done" ] && break
  [ "$state" = "failed" ] && { echo "FAIL: job failed"; exit 1; }
  [ "$i" = 60 ] && { echo "FAIL: job jamais fini (state=$state)"; exit 1; }
  sleep 2
done

echo "==> 6. Stats non vides"
total=$(curl -fsS -b "$JAR" "$FRONTEND/api/v1/sessions/$sid/stats" \
  | "$PY" -c 'import json,sys; print(json.load(sys.stdin).get("total_hits", 0))')
[ "$total" = "2" ] || { echo "FAIL: total_hits=$total attendu 2"; exit 1; }

echo "==> 7. Export CSV"
curl -fsS -b "$JAR" -o "$WORK_DIR/smoke_export.csv" \
  "$FRONTEND/api/v1/sessions/$sid/top-urls?format=csv"
[ -s "$WORK_DIR/smoke_export.csv" ] || { echo "FAIL: export vide"; exit 1; }

echo "==> 8. Logout → cookies purgés, route re-protégée"
curl -fsS -b "$JAR" -c "$JAR" -X POST "$FRONTEND/api/auth/logout" >/dev/null
code=$(curl -s -b "$JAR" -o /dev/null -w '%{http_code}' "$FRONTEND/api/v1/sessions")
[ "$code" = "401" ] || { echo "FAIL: attendu 401 après logout, reçu $code"; exit 1; }

echo "SMOKE OK — login, upload, stats, export, logout via BFF authentifié"

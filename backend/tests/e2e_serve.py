"""Backend FastAPI démarré pour les tests E2E Playwright.

Usage (via playwright.config.ts ``webServer``) :

    PORT=8990 uv run python -m logs_analyzer.tests.e2e_serve

Variables d'environnement appliquées (``setdefault`` — surchargeables) :
    DATA_DIR                       répertoire temporaire (mkdtemp).
    AUTH_REQUIRED=false            défaut local ; ``playwright.config.ts``
                                   passe ``AUTH_REQUIRED=true`` (audit
                                   P0.1) et les specs s'authentifient via
                                   le projet "setup" (login BFF +
                                   storageState cookies).
    RATE_LIMIT_ENABLED=false       laisse passer toutes les requêtes.
    CELERY_TASK_ALWAYS_EAGER=true  ingest synchrone, pas de Redis.
    SQL_CONSOLE_ENABLED=true       expose le SQL Explorer pour les tests.
    IP_RANGES_AUTOSTART=false      pas de bootstrap réseau.

Seed minimal :
    Une session avec l'UUID magique des fixtures Playwright
    (``11111111-2222-3333-4444-555555555555``), status="processed", quotas
    initiaux à 0. Les tests qui visitent ``/sessions/{id}/...`` peuvent
    donc résoudre ``getSession()`` SSR-side.
"""

from __future__ import annotations

import contextlib
import os
import sys
import tempfile
from pathlib import Path

E2E_SESSION_ID = "11111111-2222-3333-4444-555555555555"
E2E_PROJECT_ID = "00000000-0000-0000-0000-0000000000e2"

# T-B-50 — credentials admin déterministes pour les tests e2e du flow JWT.
# Ces valeurs sont exposées dans le repo (test fixture) ; ne JAMAIS les
# réutiliser en prod. Le hash est calculé une fois pour ``E2E_ADMIN_PASSWORD``
# via ``python -m logs_analyzer.services.auth_service hash 'e2e-admin-password'``.
E2E_ADMIN_EMAIL = "admin-e2e@example.com"
E2E_ADMIN_PASSWORD = "e2e-admin-password"
E2E_JWT_SECRET = "e2e-jwt-secret-not-for-prod-deterministic-32-chars"


def _bootstrap_env() -> Path:
    tmp_root = Path(tempfile.mkdtemp(prefix="logs-analyzer-e2e-"))
    (tmp_root / "sessions").mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("DATA_DIR", str(tmp_root))
    os.environ.setdefault("AUTH_REQUIRED", "false")
    os.environ.setdefault("RATE_LIMIT_ENABLED", "false")
    os.environ.setdefault("CELERY_TASK_ALWAYS_EAGER", "true")
    os.environ.setdefault("SQL_CONSOLE_ENABLED", "true")
    os.environ.setdefault("IP_RANGES_AUTOSTART", "false")
    os.environ.setdefault("IP_RANGES_REFRESH_HOURS", "0")
    os.environ.setdefault("LOG_LEVEL", "WARNING")
    # T-B-50 — seed l'admin pour les tests du flow JWT (login/refresh/logout).
    # Calculé à chaque démarrage car le hash Argon2 dépend du salt random ;
    # garder un hash hardcodé serait fragile vis-à-vis d'un bump d'algorithme.
    os.environ.setdefault("JWT_SECRET", E2E_JWT_SECRET)
    os.environ.setdefault("ADMIN_EMAIL", E2E_ADMIN_EMAIL)
    if "ADMIN_PASSWORD_ARGON2" not in os.environ:
        from logs_analyzer.services.auth_service import hash_password

        os.environ["ADMIN_PASSWORD_ARGON2"] = hash_password(E2E_ADMIN_PASSWORD)
    return tmp_root


def _seed_session() -> None:
    """Crée une session avec l'UUID attendu par e2e/fixtures.ts."""
    from logs_analyzer import metadata

    metadata.init_db()
    now = metadata._now()  # type: ignore[attr-defined]
    with metadata._conn() as c:  # type: ignore[attr-defined]
        # Projet par défaut (les migrations le créent ; on est tolérant).
        with contextlib.suppress(Exception):
            cols = {row[1] for row in c.execute("PRAGMA table_info(projects)").fetchall()}
            if cols:
                c.execute(
                    "INSERT OR IGNORE INTO projects (id, slug, label, created_at, updated_at) "
                    "VALUES (?, 'e2e', 'E2E', ?, ?)",
                    (E2E_PROJECT_ID, now, now),
                )

        cols = {row[1] for row in c.execute("PRAGMA table_info(sessions)").fetchall()}
        has_project = "project_id" in cols
        if has_project:
            c.execute(
                """INSERT OR REPLACE INTO sessions
                   (id, label, site_url, status, created_at, updated_at, project_id, uploaded_bytes,
                    file_name, total_hits, googlebot_hits, ai_bot_hits, spoofed_hits)
                   VALUES (?, ?, ?, 'processed', ?, ?, ?, 0, ?, ?, ?, ?, ?)""",
                (
                    E2E_SESSION_ID,
                    "shop.example.com — avril 2026",
                    "https://shop.example.com",
                    now,
                    now,
                    E2E_PROJECT_ID,
                    "logs.gz",
                    21930,
                    5580,
                    320,
                    0,
                ),
            )
        else:
            c.execute(
                """INSERT OR REPLACE INTO sessions
                   (id, label, site_url, status, created_at, updated_at,
                    file_name, total_hits, googlebot_hits, ai_bot_hits, spoofed_hits)
                   VALUES (?, ?, ?, 'processed', ?, ?, ?, ?, ?, ?, ?)""",
                (
                    E2E_SESSION_ID,
                    "shop.example.com — avril 2026",
                    "https://shop.example.com",
                    now,
                    now,
                    "logs.gz",
                    21930,
                    5580,
                    320,
                    0,
                ),
            )


def main() -> int:
    _bootstrap_env()

    # `get_settings` est lru_cached — clear avant la 1re instantiation puis
    # force un read pour ancrer les valeurs avant les imports plus profonds
    # (sinon un module qui importe metadata avant ce point peut figer un
    # vieux cache settings).
    from logs_analyzer import config as config_mod

    config_mod.get_settings.cache_clear()
    config_mod.get_settings()

    _seed_session()

    # Construit l'app dans CE process pour qu'elle hérite du cache settings
    # déjà clear et de l'env DATA_DIR / RATE_LIMIT_ENABLED. Si on passait le
    # path en string ("logs_analyzer.main:create_app"), uvicorn re-exécute
    # une fresh import (potentiellement avant que pydantic-settings revoit
    # nos env vars).
    from logs_analyzer.main import create_app

    app = create_app()

    import uvicorn

    port = int(os.environ.get("PORT", "8990"))
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=port,
        log_level="warning",
        access_log=False,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

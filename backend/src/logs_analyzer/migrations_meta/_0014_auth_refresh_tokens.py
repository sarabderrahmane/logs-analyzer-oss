"""Migration meta 0014 — table ``auth_refresh_tokens`` (T-B-50).

Tracking des JTI (JWT ID) des refresh tokens émis. Permet la **rotation** :
chaque ``POST /auth/refresh`` révoque le JTI consommé et insère un nouveau
row pour le refresh émis en retour. Sans cette table, un refresh volé reste
valide jusqu'à sa date d'expiration naturelle (7 j par défaut).

Cleanup : un cron Celery beat optionnel peut purger les rows expirés (voir
``services/auth_service.py::purge_expired_refresh_tokens``).
"""

from __future__ import annotations

import sqlite3


def up_sqlite(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS auth_refresh_tokens (
            jti          TEXT PRIMARY KEY,
            subject      TEXT NOT NULL,
            issued_at    TEXT NOT NULL,
            expires_at   TEXT NOT NULL,
            revoked_at   TEXT
        );
        -- Index sur expires_at pour faciliter le cleanup périodique des
        -- rows expirés. Pas d'index sur subject : single-admin pour
        -- l'instant, la table reste petite (1 row actif par admin login).
        CREATE INDEX IF NOT EXISTS idx_auth_refresh_expires
          ON auth_refresh_tokens(expires_at);
        """
    )

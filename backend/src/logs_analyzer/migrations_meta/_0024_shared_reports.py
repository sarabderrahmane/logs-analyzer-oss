"""Migration meta 0024 — partage sécurisé du rapport (phase 6.6 étape 3).

``shared_reports`` stocke un SNAPSHOT HTML du rapport de session sous un
ID court non devinable (``token_urlsafe``), avec expiration. Le rapport
est figé au moment du partage (audit ponctuel), non recalculé à chaque
ouverture. Réutilise le même modèle que ``shared_views`` (phase 5.7).
"""

from __future__ import annotations

import sqlite3


def up_sqlite(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS shared_reports (
            id          TEXT PRIMARY KEY,   -- token_urlsafe, capability
            session_id  TEXT NOT NULL,
            html        TEXT NOT NULL,      -- snapshot figé du rapport
            created_by  TEXT,
            created_at  TEXT NOT NULL,
            expires_at  TEXT                -- ISO UTC ; NULL = sans expiration
        );
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_shared_reports_session ON shared_reports(session_id);"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_shared_reports_expires ON shared_reports(expires_at);"
    )

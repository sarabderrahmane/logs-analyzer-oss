"""Migration meta 0018 — liens courts de partage de vues (phase 5.7).

L'audit UX relève que le partage copie tout le QueryState compressé dans
le hash URL, au-delà de 2 000 caractères. ``shared_views`` stocke l'état
côté serveur sous un ID court URL-safe, avec expiration.
"""

from __future__ import annotations

import sqlite3


def up_sqlite(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS shared_views (
            id          TEXT PRIMARY KEY,   -- ID court URL-safe (token_urlsafe)
            session_id  TEXT NOT NULL,
            state_json  TEXT NOT NULL,      -- QueryState de l'explorateur
            created_by  TEXT NOT NULL,
            created_at  TEXT NOT NULL,
            expires_at  TEXT                -- ISO UTC ; NULL = sans expiration
        );
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_shared_views_session ON shared_views(session_id);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_shared_views_expires ON shared_views(expires_at);")

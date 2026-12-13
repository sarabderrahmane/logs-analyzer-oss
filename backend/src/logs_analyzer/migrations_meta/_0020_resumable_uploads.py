"""Migration meta 0020 — uploads résumables (phase 5.3).

L'audit UX relève que les fichiers jusqu'à 2 Go partent en une seule
requête XHR et redémarrent de zéro après une rupture réseau.
``resumable_uploads`` suit l'état de chaque upload par chunks : offset
reçu, paramètres d'ingestion figés à la création, chemin du fichier
``.part`` en staging. Le job Celery n'est créé qu'au ``/complete`` —
une annulation avant ne laisse donc aucune session partielle.
"""

from __future__ import annotations

import sqlite3


def up_sqlite(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS resumable_uploads (
            id                  TEXT PRIMARY KEY,   -- token_urlsafe
            session_id          TEXT NOT NULL,
            file_name           TEXT NOT NULL,
            size_bytes          INTEGER NOT NULL,
            received_bytes      INTEGER NOT NULL DEFAULT 0,
            status              TEXT NOT NULL DEFAULT 'pending',
                                -- pending | completed | cancelled
            mode                TEXT NOT NULL DEFAULT 'append',
            timezone            TEXT,
            response_time_unit  TEXT,
            staging_path        TEXT NOT NULL,      -- fichier .part
            created_by          TEXT,
            created_at          TEXT NOT NULL,
            updated_at          TEXT NOT NULL
        );
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_resumable_uploads_session ON resumable_uploads(session_id);"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_resumable_uploads_status"
        " ON resumable_uploads(status, updated_at);"
    )

"""Migration meta 0021 — segments nommés centralisés (phase 6.1 étape 1).

L'audit (écart Oncrawl/Botify) relève que les segmentations n'existent
que comme convention frontend dans ``session_views``, verrouillées à
une session. ``segments`` en fait une entité de première classe :

- portée ``session`` / ``project`` / ``global`` — un segment défini au
  niveau projet s'applique à toutes les sessions du projet ;
- ``params_json`` : dict whitelisté des filtres backend (url_glob,
  section, template, status, bot_family, host, indexable…) ;
- versionnage : ``version`` incrémenté à chaque modification, l'état
  précédent est snapshotté dans ``segment_revisions``.
"""

from __future__ import annotations

import sqlite3


def up_sqlite(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS segments (
            id          TEXT PRIMARY KEY,   -- token_urlsafe
            name        TEXT NOT NULL,
            description TEXT,
            scope       TEXT NOT NULL,      -- session | project | global
            session_id  TEXT,               -- renseigné si scope=session
            project_id  TEXT,               -- renseigné si scope=project
            params_json TEXT NOT NULL,
            version     INTEGER NOT NULL DEFAULT 1,
            created_by  TEXT,
            created_at  TEXT NOT NULL,
            updated_at  TEXT NOT NULL
        );
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_segments_session ON segments(session_id);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_segments_project ON segments(project_id);")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS segment_revisions (
            segment_id  TEXT NOT NULL,
            version     INTEGER NOT NULL,
            name        TEXT NOT NULL,
            params_json TEXT NOT NULL,
            updated_by  TEXT,
            updated_at  TEXT NOT NULL,
            PRIMARY KEY (segment_id, version)
        );
        """
    )

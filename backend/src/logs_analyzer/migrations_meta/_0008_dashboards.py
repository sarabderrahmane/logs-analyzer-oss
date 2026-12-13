"""Migration meta 0008 — table ``dashboard_layouts`` (Phase G).

Persistence serveur des dashboards composer. Remplace le localStorage
côté frontend pour permettre le partage en équipe agence + un lien
public en lecture seule via ``share_token``.

Le ``share_token`` est nullable (dashboards privés par défaut) et est
généré à la demande via ``POST /dashboards/{id}/share``. Il est
révocable via ``DELETE /dashboards/{id}/share``.
"""

from __future__ import annotations

import sqlite3


def up_sqlite(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS dashboard_layouts (
            id            TEXT PRIMARY KEY,
            project_id    TEXT,
            session_id    TEXT,
            name          TEXT NOT NULL,
            slug          TEXT,
            layout_json   TEXT NOT NULL DEFAULT '{}',
            share_token   TEXT UNIQUE,
            created_by    TEXT,
            created_at    TEXT NOT NULL,
            updated_at    TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_dashboards_project ON dashboard_layouts(project_id);
        CREATE INDEX IF NOT EXISTS idx_dashboards_session ON dashboard_layouts(session_id);
        CREATE INDEX IF NOT EXISTS idx_dashboards_share ON dashboard_layouts(share_token);
        CREATE INDEX IF NOT EXISTS idx_dashboards_updated ON dashboard_layouts(updated_at DESC);
        """
    )

"""Migration meta 0004 — table ``session_annotations`` (T-B-44).

Annotations cross-session : releases, migrations, incidents, notes.
Permettent au frontend d'overlay des markers sur les timelines analytics.
"""

from __future__ import annotations

import sqlite3


def up_sqlite(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS session_annotations (
            id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            ts TEXT NOT NULL,
            label TEXT NOT NULL,
            description TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_annotations_session ON session_annotations(session_id);
        CREATE INDEX IF NOT EXISTS idx_annotations_ts ON session_annotations(ts);
        CREATE INDEX IF NOT EXISTS idx_annotations_kind ON session_annotations(kind);
        """
    )

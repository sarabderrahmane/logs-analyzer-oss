"""Migration meta 0012 - statuts persistants des insights."""

from __future__ import annotations

import sqlite3


def up_sqlite(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS session_insight_statuses (
            session_id TEXT NOT NULL,
            insight_key TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'todo'
                CHECK (status IN ('todo', 'ignored', 'resolved')),
            note TEXT,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (session_id, insight_key)
        );
        CREATE INDEX IF NOT EXISTS idx_insight_statuses_session
            ON session_insight_statuses(session_id);
        CREATE INDEX IF NOT EXISTS idx_insight_statuses_status
            ON session_insight_statuses(status);
        """
    )

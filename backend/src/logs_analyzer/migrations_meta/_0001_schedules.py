"""Migration meta 0001 — table ``session_schedules`` (T-B-35)."""

from __future__ import annotations

import sqlite3


def up_sqlite(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS session_schedules (
            id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL,
            cron TEXT NOT NULL,
            source_kind TEXT NOT NULL DEFAULT 'manual',
            source_config_json TEXT,
            enabled INTEGER NOT NULL DEFAULT 1,
            last_run_at TEXT,
            next_run_at TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_schedules_session ON session_schedules(session_id);
        CREATE INDEX IF NOT EXISTS idx_schedules_next ON session_schedules(next_run_at);
        CREATE INDEX IF NOT EXISTS idx_schedules_enabled ON session_schedules(enabled);
        """
    )

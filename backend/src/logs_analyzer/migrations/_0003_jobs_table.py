"""Migration 0003 — table SQLite ``jobs`` (T-B-10).

Stocke les jobs Celery (ingest, et plus en Phase 4 : sitemap-fetch,
gsc-sync, etc.).
"""

from __future__ import annotations

import sqlite3


def up_sqlite(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS jobs (
            id TEXT PRIMARY KEY,
            session_id TEXT,
            kind TEXT NOT NULL,
            state TEXT NOT NULL DEFAULT 'queued',
            progress_pct REAL NOT NULL DEFAULT 0.0,
            hits_processed INTEGER NOT NULL DEFAULT 0,
            error TEXT,
            file_name TEXT,
            file_path TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_jobs_session ON jobs(session_id);
        CREATE INDEX IF NOT EXISTS idx_jobs_state ON jobs(state);
        CREATE INDEX IF NOT EXISTS idx_jobs_created ON jobs(created_at DESC);
        """
    )

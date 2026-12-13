"""Migration meta 0003 — table ``session_insights`` (T-B-43).

Stockage cross-session (SQLite) plutôt que par-session (DuckDB) :
- Les insights vont être listés dans une UI dashboard agrégée plus tard
  (Phase 4) où il faudra croiser plusieurs sessions.
- 1 seul fichier à backuper (la metadata est déjà sauvegardée).
- Pas besoin du SQL columnar de DuckDB : on lit ≤ 100 insights / session.
"""

from __future__ import annotations

import sqlite3


def up_sqlite(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS session_insights (
            id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL,
            pattern TEXT NOT NULL,
            severity TEXT NOT NULL,
            title TEXT NOT NULL,
            summary TEXT NOT NULL,
            evidence_json TEXT NOT NULL DEFAULT '{}',
            score INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_insights_session ON session_insights(session_id);
        CREATE INDEX IF NOT EXISTS idx_insights_severity ON session_insights(severity);
        CREATE INDEX IF NOT EXISTS idx_insights_pattern ON session_insights(pattern);
        CREATE INDEX IF NOT EXISTS idx_insights_created ON session_insights(created_at DESC);
        """
    )

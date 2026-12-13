"""Migration meta 0011 - compteurs de volume upload accepte par session."""

from __future__ import annotations

import sqlite3

from logs_analyzer.db.dialect import column_exists
from logs_analyzer.sqlite_util import metadata_dialect


def up_sqlite(conn: sqlite3.Connection) -> None:
    if not column_exists(conn, "sessions", "uploaded_bytes", metadata_dialect()):
        conn.execute("ALTER TABLE sessions ADD COLUMN uploaded_bytes INTEGER NOT NULL DEFAULT 0")

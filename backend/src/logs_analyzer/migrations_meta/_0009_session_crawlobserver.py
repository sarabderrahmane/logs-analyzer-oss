"""Migration meta 0009 — auto-crawl CrawlObserver lie a une session.

Ajoute deux colonnes sur ``sessions`` pour persister le lien avec un
crawl distant declenche automatiquement au moment de l'upload :

- ``crawlobserver_session_id`` : id de la session CrawlObserver creee
  via ``POST /crawl``. Permet au frontend de poller ``/progress`` et
  d'importer plus tard le ``.jsonl.gz``.
- ``crawlobserver_status`` : state textuel local (``triggered``,
  ``failed``, ``imported``, NULL si non declenche). Volontairement
  decouple du state cote CrawlObserver pour ne pas se synchroniser
  inutilement a chaque poll.
"""

from __future__ import annotations

import sqlite3

from logs_analyzer.db.dialect import column_exists
from logs_analyzer.sqlite_util import metadata_dialect


def up_sqlite(conn: sqlite3.Connection) -> None:
    dialect = metadata_dialect()
    if not column_exists(conn, "sessions", "crawlobserver_session_id", dialect):
        conn.execute("ALTER TABLE sessions ADD COLUMN crawlobserver_session_id TEXT")
    if not column_exists(conn, "sessions", "crawlobserver_status", dialect):
        conn.execute("ALTER TABLE sessions ADD COLUMN crawlobserver_status TEXT")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_sessions_co_session ON sessions(crawlobserver_session_id)"
    )

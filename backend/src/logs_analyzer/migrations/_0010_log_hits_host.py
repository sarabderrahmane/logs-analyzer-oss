"""Migration 0010 — colonne ``host`` sur ``log_hits`` (T-B-54 phase 1).

Permet d'ingerer plusieurs vhosts (Apache ``ServerName`` ou JSON
``host``/``Host`` Cloudflare) dans une meme session DuckDB et de filtrer
ensuite via ``?host=``. La colonne est NULLABLE (default NULL) : les
sessions existantes ne contiennent que des hits sans host, ce qui est
strictement equivalent au comportement pre-T-B-54.

Phase 2 (a venir) cablera le filtre ``?host=`` cote aggregators / API.
"""

from __future__ import annotations

import duckdb


def up_duckdb(conn: duckdb.DuckDBPyConnection) -> None:
    cols = {row[1] for row in conn.execute("PRAGMA table_info('log_hits')").fetchall()}
    if "host" not in cols:
        conn.execute("ALTER TABLE log_hits ADD COLUMN host VARCHAR")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_hits_host ON log_hits(host, ts);")

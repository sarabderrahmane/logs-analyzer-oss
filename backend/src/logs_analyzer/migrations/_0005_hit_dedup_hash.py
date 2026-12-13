"""Migration 0005 — colonne ``hit_signature UUID`` (T-B-34).

Permet de dédupliquer des hits via SHA-256 tronqué 128 bits sur
``ts || client_ip || method || url_path || url_query || status``.
"""

from __future__ import annotations

import duckdb


def up_duckdb(conn: duckdb.DuckDBPyConnection) -> None:
    # Idempotent — DuckDB ne supporte pas IF NOT EXISTS sur ADD COLUMN
    cols = conn.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_name = 'log_hits' AND column_name = 'hit_signature'"
    ).fetchall()
    if not cols:
        conn.execute("ALTER TABLE log_hits ADD COLUMN hit_signature UUID;")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_hits_signature ON log_hits(hit_signature);")

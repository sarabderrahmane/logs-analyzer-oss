"""Migration 0002 — url_full_hash UBIGINT → UUID, ts assumé UTC aware.

Pour les DuckDB existantes (créées avant T-B-09 + T-B-05) :
- Détecte le type actuel de ``url_full_hash`` ; si déjà UUID, no-op.
- Sinon, CTAS avec re-hash de chaque (url_path, url_query) en blake2b 128.
- Les timestamps stockés dans DuckDB sont supposés UTC ; on n'altère pas
  les valeurs (les nouveaux ingest produiront aware-UTC, les anciens
  étaient déjà sauvegardés en UTC naïf de fait).

Idempotente : safe à ré-exécuter.
"""

from __future__ import annotations

import hashlib
import uuid
from typing import Any

import duckdb


def _hash_url(url_path: str, url_query: str) -> uuid.UUID:
    raw = f"{url_path}?{url_query}".encode("utf-8", errors="replace")
    return uuid.UUID(bytes=hashlib.blake2b(raw, digest_size=16).digest())


def _column_type(conn: duckdb.DuckDBPyConnection, table: str, col: str) -> str | None:
    """Retourne le type DuckDB d'une colonne, ou None si absente."""
    try:
        rows = conn.execute(
            "SELECT data_type FROM information_schema.columns "
            "WHERE table_name = ? AND column_name = ?",
            (table, col),
        ).fetchall()
    except duckdb.Error:
        return None
    if not rows:
        return None
    return str(rows[0][0]).upper()


def up_duckdb(conn: duckdb.DuckDBPyConnection) -> None:
    col_type = _column_type(conn, "log_hits", "url_full_hash")
    if col_type is None:
        # Pas de table log_hits encore (DB neuve, 0001 a juste tourné). No-op.
        return
    if col_type == "UUID":
        # Migration déjà appliquée (DB neuve créée par 0001 avec UUID).
        return

    # Migration : CTAS avec re-hash.
    # Étape 1 : ajouter colonne url_full_hash_new UUID.
    conn.execute("ALTER TABLE log_hits ADD COLUMN url_full_hash_new UUID;")

    # Étape 2 : remplir via re-hash. DuckDB ne sait pas faire blake2b natif,
    # donc on extrait toutes les paires distinctes en Python.
    pairs: list[tuple[str, str]] = conn.execute(
        "SELECT DISTINCT url_path, COALESCE(url_query, '') FROM log_hits"
    ).fetchall()
    if pairs:
        # Construit une map (path,query) → uuid
        rows: list[tuple[Any, Any, Any]] = [(p, q, _hash_url(p, q)) for (p, q) in pairs]
        conn.execute("CREATE TEMP TABLE _hash_map (path VARCHAR, query VARCHAR, h UUID);")
        conn.executemany(
            "INSERT INTO _hash_map VALUES (?, ?, ?)",
            rows,
        )
        conn.execute(
            """
            UPDATE log_hits
            SET url_full_hash_new = m.h
            FROM _hash_map m
            WHERE log_hits.url_path = m.path
              AND COALESCE(log_hits.url_query, '') = m.query;
            """
        )
        conn.execute("DROP TABLE _hash_map;")

    # Étape 3 : drop ancienne, rename nouvelle, recréer index.
    conn.execute("ALTER TABLE log_hits DROP COLUMN url_full_hash;")
    conn.execute("ALTER TABLE log_hits RENAME url_full_hash_new TO url_full_hash;")
    conn.execute("ALTER TABLE log_hits ALTER url_full_hash SET NOT NULL;")
    conn.execute("DROP INDEX IF EXISTS idx_hits_url;")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_hits_url ON log_hits(url_full_hash, ts);")

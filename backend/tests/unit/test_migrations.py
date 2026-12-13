"""T-B-14 — tests du runner de migrations DuckDB + SQLite."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import duckdb

from logs_analyzer.migrations import (
    DUCKDB_MIGRATIONS,
    SQLITE_MIGRATIONS,
    apply_metadata_migrations,
    apply_session_migrations,
    current_duckdb_version,
    current_sqlite_version,
)


def test_duckdb_fresh_db_applies_all_migrations(tmp_path: Path) -> None:
    db = tmp_path / "x.duckdb"
    conn = duckdb.connect(str(db))
    final = apply_session_migrations(conn)
    assert final == DUCKDB_MIGRATIONS[-1][0]
    # Table créée
    rows = conn.execute(
        "SELECT table_name FROM duckdb_tables() WHERE schema_name='main'"
    ).fetchall()
    table_names = {r[0] for r in rows}
    assert "log_hits" in table_names
    conn.close()


def test_duckdb_idempotent(tmp_path: Path) -> None:
    db = tmp_path / "x.duckdb"
    conn = duckdb.connect(str(db))
    v1 = apply_session_migrations(conn)
    v2 = apply_session_migrations(conn)
    assert v1 == v2
    # _schema_version ne grossit pas
    n = conn.execute("SELECT COUNT(*) FROM _schema_version").fetchone()
    assert n is not None
    assert n[0] == len(DUCKDB_MIGRATIONS)
    conn.close()


def test_duckdb_url_full_hash_is_uuid_after_migration(tmp_path: Path) -> None:
    """Migration 0001 + 0002 → la colonne url_full_hash est UUID."""
    db = tmp_path / "x.duckdb"
    conn = duckdb.connect(str(db))
    apply_session_migrations(conn)
    rows = conn.execute(
        "SELECT data_type FROM information_schema.columns "
        "WHERE table_name = 'log_hits' AND column_name = 'url_full_hash'"
    ).fetchall()
    assert len(rows) == 1
    assert rows[0][0].upper() == "UUID"
    conn.close()


def test_sqlite_fresh_db_applies_all_migrations(tmp_path: Path) -> None:
    db = tmp_path / "metadata.sqlite"
    conn = sqlite3.connect(str(db))
    final = apply_metadata_migrations(conn)
    assert final == SQLITE_MIGRATIONS[-1][0]
    # Tables créées
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    ).fetchall()
    names = {r[0] for r in rows}
    assert "sessions" in names
    assert "audit_log" in names
    assert "_schema_version" in names
    conn.close()


def test_sqlite_idempotent(tmp_path: Path) -> None:
    db = tmp_path / "metadata.sqlite"
    conn = sqlite3.connect(str(db))
    v1 = apply_metadata_migrations(conn)
    v2 = apply_metadata_migrations(conn)
    assert v1 == v2
    conn.close()


def test_current_version_on_empty_db(tmp_path: Path) -> None:
    db = tmp_path / "x.duckdb"
    conn = duckdb.connect(str(db))
    assert current_duckdb_version(conn) == 0
    conn.close()

    sdb = tmp_path / "y.sqlite"
    sconn = sqlite3.connect(str(sdb))
    assert current_sqlite_version(sconn) == 0
    sconn.close()


def test_duckdb_legacy_ubigint_hash_migrates_to_uuid(tmp_path: Path) -> None:
    """Simule une DB legacy (avant T-B-09) avec url_full_hash UBIGINT."""
    db = tmp_path / "legacy.duckdb"
    conn = duckdb.connect(str(db))
    # Crée la table en mode legacy (sans passer par les migrations)
    conn.execute(
        """
        CREATE TABLE log_hits (
            ts TIMESTAMP NOT NULL,
            date DATE NOT NULL,
            hour UTINYINT NOT NULL,
            method VARCHAR,
            url_path VARCHAR NOT NULL,
            url_query VARCHAR,
            url_full_hash UBIGINT NOT NULL,
            status USMALLINT NOT NULL,
            bytes_sent UINTEGER,
            response_time_ms UINTEGER,
            client_ip VARCHAR,
            user_agent VARCHAR,
            referer VARCHAR,
            bot_family VARCHAR NOT NULL,
            bot_subtype VARCHAR,
            bot_verified BOOLEAN NOT NULL,
            bot_spoofed BOOLEAN NOT NULL,
            page_template VARCHAR,
            page_indexable BOOLEAN,
            page_canonical_self BOOLEAN,
            page_depth UTINYINT
        );
        """
    )
    conn.execute(
        "INSERT INTO log_hits VALUES "
        "(TIMESTAMP '2026-04-10 14:00:00', DATE '2026-04-10', 14, "
        "'GET', '/x', '', 12345, 200, 100, 0, '1.2.3.4', 'ua', '', "
        "'googlebot', 'desktop', false, false, NULL, NULL, NULL, NULL);"
    )
    # Marquer la DB comme version 1 (initial déjà appliquée en legacy)
    conn.execute(
        "CREATE TABLE _schema_version (version INTEGER PRIMARY KEY, name VARCHAR, applied_at TIMESTAMP);"
    )
    conn.execute("INSERT INTO _schema_version VALUES (1, 'legacy_initial', CURRENT_TIMESTAMP);")

    # Run migrations → 0002 doit convertir UBIGINT → UUID
    apply_session_migrations(conn)

    # Vérifie que la colonne est maintenant UUID
    rows = conn.execute(
        "SELECT data_type FROM information_schema.columns "
        "WHERE table_name = 'log_hits' AND column_name = 'url_full_hash'"
    ).fetchall()
    assert rows[0][0].upper() == "UUID"

    # Vérifie que la donnée a été préservée
    n = conn.execute("SELECT COUNT(*) FROM log_hits").fetchone()
    assert n is not None
    assert n[0] == 1
    conn.close()


def test_duckdb_0011_backfills_bot_verification(tmp_path: Path) -> None:
    """Phase 3.1 — la migration 0011 backfill l'état tri-valué depuis les
    booléens : verified→verified, spoofed→spoofed, human/unknown→
    not_applicable, bot non tranché→inconclusive."""
    db = tmp_path / "legacy.duckdb"
    conn = duckdb.connect(str(db))
    # DB "pré-0011" : table sans les colonnes bot_verification*, version 10.
    conn.execute(
        """
        CREATE TABLE log_hits (
            ts TIMESTAMP NOT NULL,
            date DATE NOT NULL,
            hour UTINYINT NOT NULL,
            method VARCHAR,
            url_path VARCHAR NOT NULL,
            url_query VARCHAR,
            url_full_hash UUID NOT NULL,
            status USMALLINT NOT NULL,
            bytes_sent UINTEGER,
            response_time_ms UINTEGER,
            client_ip VARCHAR,
            user_agent VARCHAR,
            referer VARCHAR,
            bot_family VARCHAR NOT NULL,
            bot_subtype VARCHAR,
            bot_verified BOOLEAN NOT NULL,
            bot_spoofed BOOLEAN NOT NULL,
            page_template VARCHAR,
            page_indexable BOOLEAN,
            page_canonical_self BOOLEAN,
            page_depth UTINYINT,
            hit_signature UUID,
            host VARCHAR
        );
        """
    )
    conn.execute(
        """
        INSERT INTO log_hits (ts, date, hour, method, url_path, url_query,
            url_full_hash, status, bot_family, bot_subtype,
            bot_verified, bot_spoofed)
        VALUES
        (TIMESTAMP '2026-04-10 14:00:00', DATE '2026-04-10', 14, 'GET', '/a', '',
         uuid(), 200, 'googlebot', 'desktop', true, false),
        (TIMESTAMP '2026-04-10 14:00:01', DATE '2026-04-10', 14, 'GET', '/b', '',
         uuid(), 200, 'googlebot', 'desktop', false, true),
        (TIMESTAMP '2026-04-10 14:00:02', DATE '2026-04-10', 14, 'GET', '/c', '',
         uuid(), 200, 'human', '', false, false),
        (TIMESTAMP '2026-04-10 14:00:03', DATE '2026-04-10', 14, 'GET', '/d', '',
         uuid(), 200, 'claudebot', 'training', false, false);
        """
    )
    conn.execute(
        "CREATE TABLE _schema_version (version INTEGER PRIMARY KEY, name VARCHAR, applied_at TIMESTAMP);"
    )
    conn.execute("INSERT INTO _schema_version VALUES (10, 'legacy_pre_0011', CURRENT_TIMESTAMP);")

    apply_session_migrations(conn)

    rows = conn.execute(
        "SELECT url_path, bot_verification, bot_verification_source FROM log_hits ORDER BY url_path"
    ).fetchall()
    assert rows == [
        ("/a", "verified", "legacy"),
        ("/b", "spoofed", "legacy"),
        ("/c", "not_applicable", "none"),
        ("/d", "inconclusive", "none"),
    ]
    # bot_verified_at reste NULL pour les hits migrés (date de check inconnue).
    n_null = conn.execute("SELECT COUNT(*) FROM log_hits WHERE bot_verified_at IS NULL").fetchone()
    assert n_null is not None and n_null[0] == 4
    conn.close()

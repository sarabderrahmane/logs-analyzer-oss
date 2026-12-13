"""T-B-14 — Runner de migrations idempotent (DuckDB + SQLite)."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import Any

import duckdb
import structlog

from logs_analyzer.db.dialect import Dialect, now_expr
from logs_analyzer.migrations import (
    _0001_initial,
    _0002_url_hash_uuid_tz_aware,
    _0003_jobs_table,
    _0004_sitemap_urls,
    _0005_hit_dedup_hash,
    _0006_crawlobserver_import,
    _0007_log_manager,
    _0008_gsc,
    _0009_analytics_cache,
    _0010_log_hits_host,
    _0011_bot_verification,
    _0012_url_metrics,
)
from logs_analyzer.migrations._lock import migration_lock
from logs_analyzer.sqlite_util import metadata_dialect

log = structlog.get_logger()


# ---------------------------------------------------------------------------
# Registre — l'ordre = ordre d'application
# ---------------------------------------------------------------------------


DuckdbMigration = Callable[[duckdb.DuckDBPyConnection], None]
SqliteMigration = Callable[[sqlite3.Connection], None]


DUCKDB_MIGRATIONS: list[tuple[int, str, DuckdbMigration]] = [
    (1, "initial", _0001_initial.up_duckdb),
    (2, "url_hash_uuid_tz_aware", _0002_url_hash_uuid_tz_aware.up_duckdb),
    (4, "sitemap_urls", _0004_sitemap_urls.up_duckdb),
    (5, "hit_dedup_hash", _0005_hit_dedup_hash.up_duckdb),
    (6, "crawlobserver_import", _0006_crawlobserver_import.up_duckdb),
    (7, "log_manager", _0007_log_manager.up_duckdb),
    (8, "gsc", _0008_gsc.up_duckdb),
    (9, "analytics_cache", _0009_analytics_cache.up_duckdb),
    (10, "log_hits_host", _0010_log_hits_host.up_duckdb),
    (11, "bot_verification", _0011_bot_verification.up_duckdb),
    (12, "url_metrics", _0012_url_metrics.up_duckdb),
]


SQLITE_MIGRATIONS: list[tuple[int, str, SqliteMigration]] = [
    (1, "initial", _0001_initial.up_sqlite),
    # 0002 ne touche pas SQLite, pas d'entrée.
    (3, "jobs_table", _0003_jobs_table.up_sqlite),
]


# ---------------------------------------------------------------------------
# Version table helpers
# ---------------------------------------------------------------------------


def _ensure_duckdb_version_table(conn: duckdb.DuckDBPyConnection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS _schema_version "
        "(version INTEGER PRIMARY KEY, name VARCHAR, applied_at TIMESTAMP);"
    )


def _ensure_sqlite_version_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS _schema_version "
        "(version INTEGER PRIMARY KEY, name TEXT, applied_at TEXT);"
    )


def current_duckdb_version(conn: duckdb.DuckDBPyConnection) -> int:
    _ensure_duckdb_version_table(conn)
    row = conn.execute("SELECT COALESCE(MAX(version), 0) FROM _schema_version").fetchone()
    return int(row[0]) if row else 0


def current_sqlite_version(conn: sqlite3.Connection) -> int:
    _ensure_sqlite_version_table(conn)
    row = conn.execute("SELECT COALESCE(MAX(version), 0) FROM _schema_version").fetchone()
    return int(row[0]) if row else 0


# ---------------------------------------------------------------------------
# Apply
# ---------------------------------------------------------------------------


def apply_session_migrations(conn: duckdb.DuckDBPyConnection) -> int:
    """Applique toutes les migrations DuckDB pendantes. Retourne la version finale."""
    current = current_duckdb_version(conn)
    applied = 0
    for version, name, fn in DUCKDB_MIGRATIONS:
        if version <= current:
            continue
        log.info("migrations.duckdb.apply", version=version, name=name)
        fn(conn)
        conn.execute(
            "INSERT INTO _schema_version (version, name, applied_at) "
            "VALUES (?, ?, CURRENT_TIMESTAMP)",
            (version, name),
        )
        applied += 1
    final = current_duckdb_version(conn)
    if applied:
        log.info("migrations.duckdb.done", final_version=final, applied=applied)
    return final


def apply_metadata_migrations(conn: sqlite3.Connection) -> int:
    """Applique toutes les migrations SQLite metadata pendantes.

    Sérialisé par un verrou fichier inter-processus : les workers gunicorn
    bootent en parallèle et sans cela deux workers insèrent la même
    version → IntegrityError → worker exit (cf ``migrations/_lock.py``).
    """
    if metadata_dialect() is Dialect.POSTGRES:
        # Pas de fichier à verrouiller : verrou consultatif PostgreSQL
        # (niveau session) pour sérialiser les workers concurrents.
        conn.execute("SELECT pg_advisory_lock(44014)")
        try:
            return _apply_metadata_migrations_locked(conn)
        finally:
            conn.execute("SELECT pg_advisory_unlock(44014)")
            conn.commit()
    row = conn.execute("SELECT file FROM pragma_database_list WHERE name = 'main'").fetchone()
    db_file = str(row[0]) if row and row[0] else ""
    if not db_file:  # DB en mémoire (tests) : pas de concurrence process.
        return _apply_metadata_migrations_locked(conn)
    with migration_lock(db_file):
        return _apply_metadata_migrations_locked(conn)


def _apply_metadata_migrations_locked(conn: sqlite3.Connection) -> int:
    current = current_sqlite_version(conn)
    applied = 0
    for version, name, fn in SQLITE_MIGRATIONS:
        if version <= current:
            continue
        log.info("migrations.sqlite.apply", version=version, name=name)
        fn(conn)
        conn.execute(
            "INSERT INTO _schema_version (version, name, applied_at) "  # noqa: S608
            f"VALUES (?, ?, {now_expr(metadata_dialect())})",
            (version, name),
        )
        conn.commit()
        applied += 1
    final = current_sqlite_version(conn)
    if applied:
        log.info("migrations.sqlite.done", final_version=final, applied=applied)
    return final


def apply_metadata_migrations_at(metadata_db_path: Any) -> int:
    """Helper qui ouvre la DB metadata, applique, ferme."""
    from logs_analyzer.sqlite_util import connect_metadata

    conn = connect_metadata(metadata_db_path)
    try:
        return apply_metadata_migrations(conn)
    finally:
        conn.close()

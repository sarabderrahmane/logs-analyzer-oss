"""T-B-35 / T-B-38 — Migrations SQLite metadata.

Pendant que ``migrations/`` héberge le couple DuckDB-par-session +
SQLite metadata principal (sessions/jobs/audit_log), ce package isole
les tables transverses *opérationnelles* :

- ``session_schedules`` (T-B-35),
- ``session_views`` (T-B-38).

Le pattern est strictement le même que ``migrations/``: chaque module
expose ``up_sqlite(conn)``, et :func:`apply_meta_migrations` les rejoue
contre la même DB SQLite metadata via une table ``_schema_version_meta``
distincte (pour ne pas entrer en conflit avec ``_schema_version`` du
runner principal).
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable

import structlog

from logs_analyzer.db.dialect import Dialect, now_expr
from logs_analyzer.migrations._lock import migration_lock
from logs_analyzer.migrations_meta import (
    _0001_schedules,
    _0002_session_views,
    _0003_insights,
    _0004_annotations,
    _0005_tenancy,
    _0006_webhooks,
    _0007_alerts,
    _0008_dashboards,
    _0009_session_crawlobserver,
    _0010_session_google,
    _0011_session_upload_quotas,
    _0012_insight_statuses,
    _0013_export_schedules,
    _0014_auth_refresh_tokens,
    _0015_auth_users,
    _0016_alert_state,
    _0017_log_sources,
    _0018_shared_views,
    _0019_project_memberships,
    _0020_resumable_uploads,
    _0021_segments,
    _0022_alert_ack,
    _0023_alert_segment,
    _0024_shared_reports,
)
from logs_analyzer.sqlite_util import metadata_dialect

log = structlog.get_logger()


SqliteMetaMigration = Callable[[sqlite3.Connection], None]


META_MIGRATIONS: list[tuple[int, str, SqliteMetaMigration]] = [
    (1, "schedules", _0001_schedules.up_sqlite),
    (2, "session_views", _0002_session_views.up_sqlite),
    (3, "session_insights", _0003_insights.up_sqlite),
    (4, "session_annotations", _0004_annotations.up_sqlite),
    (5, "tenancy", _0005_tenancy.up_sqlite),
    (6, "webhooks", _0006_webhooks.up_sqlite),
    (7, "alerts", _0007_alerts.up_sqlite),
    (8, "dashboards", _0008_dashboards.up_sqlite),
    (9, "session_crawlobserver", _0009_session_crawlobserver.up_sqlite),
    (10, "session_google", _0010_session_google.up_sqlite),
    (11, "session_upload_quotas", _0011_session_upload_quotas.up_sqlite),
    (12, "insight_statuses", _0012_insight_statuses.up_sqlite),
    (13, "export_schedules", _0013_export_schedules.up_sqlite),
    (14, "auth_refresh_tokens", _0014_auth_refresh_tokens.up_sqlite),
    (15, "auth_users", _0015_auth_users.up_sqlite),
    (16, "alert_state", _0016_alert_state.up_sqlite),
    (17, "log_sources", _0017_log_sources.up_sqlite),
    (18, "shared_views", _0018_shared_views.up_sqlite),
    (19, "project_memberships", _0019_project_memberships.up_sqlite),
    (20, "resumable_uploads", _0020_resumable_uploads.up_sqlite),
    (21, "segments", _0021_segments.up_sqlite),
    (22, "alert_ack", _0022_alert_ack.up_sqlite),
    (23, "alert_segment", _0023_alert_segment.up_sqlite),
    (24, "shared_reports", _0024_shared_reports.up_sqlite),
]


def _ensure_version_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS _schema_version_meta "
        "(version INTEGER PRIMARY KEY, name TEXT, applied_at TEXT);"
    )


def current_meta_version(conn: sqlite3.Connection) -> int:
    _ensure_version_table(conn)
    row = conn.execute("SELECT COALESCE(MAX(version), 0) FROM _schema_version_meta").fetchone()
    return int(row[0]) if row else 0


def _main_db_file(conn: sqlite3.Connection) -> str:
    row = conn.execute("SELECT file FROM pragma_database_list WHERE name = 'main'").fetchone()
    return str(row[0]) if row and row[0] else ""


def apply_meta_migrations(conn: sqlite3.Connection) -> int:
    # Verrou inter-processus : plusieurs workers gunicorn bootent en même
    # temps — sans sérialisation, deux workers insèrent la même version →
    # IntegrityError → worker exit (cf migrations/_lock.py). La relecture
    # de la version se fait à l'intérieur du verrou : le perdant voit les
    # migrations déjà appliquées et ne fait rien.
    if metadata_dialect() is Dialect.POSTGRES:
        # Verrou consultatif PostgreSQL (niveau session) — pas de fichier.
        conn.execute("SELECT pg_advisory_lock(44024)")
        try:
            return _apply_meta_migrations_locked(conn)
        finally:
            conn.execute("SELECT pg_advisory_unlock(44024)")
            conn.commit()
    db_file = _main_db_file(conn)
    if not db_file:  # DB en mémoire (tests) : pas de concurrence process.
        return _apply_meta_migrations_locked(conn)
    with migration_lock(db_file):
        return _apply_meta_migrations_locked(conn)


def _apply_meta_migrations_locked(conn: sqlite3.Connection) -> int:
    current = current_meta_version(conn)
    applied = 0
    for version, name, fn in META_MIGRATIONS:
        if version <= current:
            continue
        log.info("migrations_meta.apply", version=version, name=name)
        fn(conn)
        conn.execute(
            "INSERT INTO _schema_version_meta (version, name, applied_at) "  # noqa: S608
            f"VALUES (?, ?, {now_expr(metadata_dialect())})",
            (version, name),
        )
        conn.commit()
        applied += 1
    return current_meta_version(conn)


__all__ = [
    "META_MIGRATIONS",
    "apply_meta_migrations",
    "current_meta_version",
]

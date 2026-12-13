"""Phase 4.4-lite (audit P1) — WAL + busy_timeout sur la metadata SQLite."""

from __future__ import annotations

from pathlib import Path

from logs_analyzer.sqlite_util import BUSY_TIMEOUT_MS, connect_metadata


def test_connect_metadata_sets_wal_and_busy_timeout(tmp_data_dir: Path) -> None:
    conn = connect_metadata()
    try:
        mode = conn.execute("PRAGMA journal_mode;").fetchone()
        assert mode is not None and mode[0].lower() == "wal"
        bt = conn.execute("PRAGMA busy_timeout;").fetchone()
        assert bt is not None and int(bt[0]) == BUSY_TIMEOUT_MS
    finally:
        conn.close()


def test_connect_metadata_explicit_path(tmp_path: Path) -> None:
    db = tmp_path / "other.sqlite"
    conn = connect_metadata(db)
    try:
        conn.execute("CREATE TABLE t (x INTEGER);")
        conn.commit()
        mode = conn.execute("PRAGMA journal_mode;").fetchone()
        assert mode is not None and mode[0].lower() == "wal"
    finally:
        conn.close()
    assert db.exists()


def test_concurrent_reader_during_write_transaction(tmp_data_dir: Path) -> None:
    """WAL : un reader peut lire pendant qu'un writer tient une transaction —
    c'était le point de contention gunicorn×4 + celery (audit P1)."""
    writer = connect_metadata()
    reader = connect_metadata()
    try:
        writer.execute("CREATE TABLE IF NOT EXISTS t (x INTEGER);")
        writer.commit()
        writer.execute("BEGIN IMMEDIATE;")
        writer.execute("INSERT INTO t VALUES (1);")
        # En mode rollback-journal, ce SELECT échouerait "database is locked"
        rows = reader.execute("SELECT COUNT(*) FROM t;").fetchone()
        assert rows is not None and rows[0] == 0  # snapshot avant commit
        writer.commit()
    finally:
        writer.close()
        reader.close()

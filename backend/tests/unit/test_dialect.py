"""Phase 4.4 — abstraction de dialecte SQL (fondation)."""

from __future__ import annotations

import sqlite3

import pytest

from logs_analyzer.db.dialect import (
    Dialect,
    column_exists,
    dialect_from_url,
    now_expr,
    rewrite_placeholders,
    upsert_sql,
)


@pytest.mark.parametrize(
    "url,expected",
    [
        ("", Dialect.SQLITE),
        (None, Dialect.SQLITE),
        ("/app/data/metadata.sqlite", Dialect.SQLITE),
        ("sqlite:///x.db", Dialect.SQLITE),
        ("postgresql://u:p@host:5432/db", Dialect.POSTGRES),
        ("postgres://u@host/db", Dialect.POSTGRES),
        ("postgresql+psycopg://u@host/db", Dialect.POSTGRES),
    ],
)
def test_dialect_from_url(url, expected) -> None:
    assert dialect_from_url(url) is expected


def test_rewrite_placeholders_sqlite_noop() -> None:
    sql = "SELECT * FROM t WHERE a = ? AND b = ?"
    assert rewrite_placeholders(sql, Dialect.SQLITE) == sql


def test_rewrite_placeholders_postgres() -> None:
    sql = "SELECT * FROM t WHERE a = ? AND b = ?"
    assert rewrite_placeholders(sql, Dialect.POSTGRES) == "SELECT * FROM t WHERE a = %s AND b = %s"


def test_rewrite_placeholders_skips_literals() -> None:
    # Le ? dans un littéral n'est pas un placeholder.
    sql = "SELECT * FROM t WHERE label = '?' AND a = ?"
    assert (
        rewrite_placeholders(sql, Dialect.POSTGRES)
        == "SELECT * FROM t WHERE label = '?' AND a = %s"
    )


def test_rewrite_placeholders_escapes_percent() -> None:
    # % littéral (LIKE) doit être doublé pour psycopg.
    sql = "SELECT * FROM t WHERE url LIKE '/blog%' AND a = ?"
    assert (
        rewrite_placeholders(sql, Dialect.POSTGRES)
        == "SELECT * FROM t WHERE url LIKE '/blog%%' AND a = %s"
    )


def test_now_expr() -> None:
    assert now_expr(Dialect.SQLITE) == "datetime('now')"
    assert now_expr(Dialect.POSTGRES) == "now()::text"


def test_upsert_sql_sqlite() -> None:
    sql = upsert_sql(
        "seg", ["id", "name"], conflict=["id"], update=["name"], dialect=Dialect.SQLITE
    )
    assert sql == "INSERT OR REPLACE INTO seg (id, name) VALUES (?, ?)"


def test_upsert_sql_postgres() -> None:
    sql = upsert_sql(
        "seg", ["id", "name"], conflict=["id"], update=["name"], dialect=Dialect.POSTGRES
    )
    assert sql == (
        "INSERT INTO seg (id, name) VALUES (?, ?) "
        "ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name"
    )


def test_upsert_sql_postgres_requires_conflict() -> None:
    with pytest.raises(ValueError):
        upsert_sql("t", ["a"], conflict=[], update=[], dialect=Dialect.POSTGRES)


def test_column_exists_sqlite() -> None:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE t (a TEXT, b INTEGER)")
    assert column_exists(conn, "t", "a", Dialect.SQLITE) is True
    assert column_exists(conn, "t", "b", Dialect.SQLITE) is True
    assert column_exists(conn, "t", "missing", Dialect.SQLITE) is False
    conn.close()


def test_metadata_dialect_defaults_to_sqlite() -> None:
    from logs_analyzer.sqlite_util import metadata_dialect

    # Défaut (metadata_db_url vide) → SQLite.
    assert metadata_dialect() is Dialect.SQLITE

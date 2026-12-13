"""Migration 0001 — schéma initial.

DuckDB : table ``log_hits`` (UUID hash) + 4 indexes.
SQLite : tables ``sessions`` + ``audit_log`` + indexes associés.
"""

from __future__ import annotations

import sqlite3

import duckdb


def up_duckdb(conn: duckdb.DuckDBPyConnection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS log_hits (
            ts                  TIMESTAMP NOT NULL,
            date                DATE NOT NULL,
            hour                UTINYINT NOT NULL,

            method              VARCHAR,
            url_path            VARCHAR NOT NULL,
            url_query           VARCHAR,
            url_full_hash       UUID NOT NULL,

            status              USMALLINT NOT NULL,
            bytes_sent          UINTEGER,
            response_time_ms    UINTEGER,

            client_ip           VARCHAR,
            user_agent          VARCHAR,
            referer             VARCHAR,

            bot_family          VARCHAR NOT NULL,
            bot_subtype         VARCHAR,
            bot_verified        BOOLEAN NOT NULL,
            bot_spoofed         BOOLEAN NOT NULL,

            page_template       VARCHAR,
            page_indexable      BOOLEAN,
            page_canonical_self BOOLEAN,
            page_depth          UTINYINT
        );
        """
    )
    for ddl in (
        "CREATE INDEX IF NOT EXISTS idx_hits_bot ON log_hits(bot_family, ts);",
        "CREATE INDEX IF NOT EXISTS idx_hits_url ON log_hits(url_full_hash, ts);",
        "CREATE INDEX IF NOT EXISTS idx_hits_status ON log_hits(status, ts);",
        "CREATE INDEX IF NOT EXISTS idx_hits_template ON log_hits(page_template, ts);",
    ):
        conn.execute(ddl)


def up_sqlite(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS sessions (
            id TEXT PRIMARY KEY,
            label TEXT NOT NULL,
            site_url TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'created',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            file_name TEXT,
            window_start TEXT,
            window_end TEXT,
            total_hits INTEGER,
            googlebot_hits INTEGER,
            ai_bot_hits INTEGER,
            spoofed_hits INTEGER,
            error TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_sessions_created ON sessions(created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_sessions_status ON sessions(status);

        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT NOT NULL,
            actor TEXT NOT NULL DEFAULT 'anonymous',
            action TEXT NOT NULL,
            target_type TEXT NOT NULL,
            target_id TEXT,
            payload_json TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit_log(ts DESC);
        CREATE INDEX IF NOT EXISTS idx_audit_actor ON audit_log(actor);
        CREATE INDEX IF NOT EXISTS idx_audit_target ON audit_log(target_type, target_id);
        CREATE INDEX IF NOT EXISTS idx_audit_action ON audit_log(action);
        """
    )

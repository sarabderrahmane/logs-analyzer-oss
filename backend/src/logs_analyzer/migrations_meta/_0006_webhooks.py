"""Migration meta 0006 — table ``webhooks`` (T-B-52).

Webhooks sortants vers Slack/Teams/HTTP-générique avec signature HMAC.
Événements : ``ingest.completed``, ``insight.created``, ``alert.fired``.
Le retry est géré côté Celery (exponential 1m/5m/30m).
"""

from __future__ import annotations

import sqlite3


def up_sqlite(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS webhooks (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            kind TEXT NOT NULL DEFAULT 'http',          -- slack | teams | http
            url TEXT NOT NULL,
            secret TEXT,                                  -- pour HMAC-SHA256
            events TEXT NOT NULL DEFAULT '',              -- CSV : event names
            enabled INTEGER NOT NULL DEFAULT 1,
            last_delivered_at TEXT,
            last_status_code INTEGER,
            last_error TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_webhooks_project ON webhooks(project_id);
        CREATE INDEX IF NOT EXISTS idx_webhooks_enabled ON webhooks(enabled);
        """
    )

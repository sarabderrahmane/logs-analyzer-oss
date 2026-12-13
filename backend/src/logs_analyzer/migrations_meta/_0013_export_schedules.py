"""Migration meta 0013 — table ``export_schedules``.

Permet de planifier des exports analytics récurrents (top-urls, by-template,
orphans, stale, sample-hits) sur une session.

Stocke uniquement la définition. Le tick Celery beat
(``tasks.export_scheduler_task.tick_export_schedules``) lit
``next_run_at <= now()``, enqueue un job d'export via
``services.export_jobs.enqueue_export_job``, puis met à jour ``last_run_at``
et ``next_run_at = croniter(cron).get_next()``.

Champs :
- ``resource`` : ``top-urls`` | ``by-template`` | ``orphans`` | ``stale`` |
  ``sample-hits``.
- ``fmt`` : ``csv`` | ``xlsx`` | ``json`` | ``parquet``.
- ``params_json`` : JSON sérialisé des filtres (bot_family, segment, sort,
  min_hits, min_days, status_min/max, url_glob…). Ré-instancié en
  ``ExportJobSpec`` à chaque tick.
"""

from __future__ import annotations

import sqlite3


def up_sqlite(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS export_schedules (
            id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL,
            resource TEXT NOT NULL,
            fmt TEXT NOT NULL,
            cron TEXT NOT NULL,
            params_json TEXT,
            enabled INTEGER NOT NULL DEFAULT 1,
            last_run_at TEXT,
            last_job_id TEXT,
            next_run_at TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_export_schedules_session
            ON export_schedules(session_id);
        CREATE INDEX IF NOT EXISTS idx_export_schedules_next
            ON export_schedules(next_run_at);
        CREATE INDEX IF NOT EXISTS idx_export_schedules_enabled
            ON export_schedules(enabled);
        """
    )

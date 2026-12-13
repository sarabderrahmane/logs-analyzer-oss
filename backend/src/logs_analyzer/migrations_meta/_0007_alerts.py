"""Migration meta 0007 — tables ``alert_rules`` + ``alert_triggers`` (Phase F).

Le moteur d'alerting évalue chaque règle activée à intervalles réguliers
(Celery beat). Une règle cible une session ou un projet, applique une
condition (cf. ``services/alerts.py:Condition`` enum) et déclenche un
webhook si la valeur dépasse le seuil. Chaque déclenchement crée un row
``alert_triggers`` pour l'historique.
"""

from __future__ import annotations

import sqlite3


def up_sqlite(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS alert_rules (
            id                 TEXT PRIMARY KEY,
            project_id         TEXT,
            target_session_id  TEXT,
            name               TEXT NOT NULL,
            kind               TEXT NOT NULL,         -- cf. AlertKind enum
            threshold          REAL NOT NULL,
            window_hours       INTEGER NOT NULL DEFAULT 24,
            min_sample_size    INTEGER NOT NULL DEFAULT 0,
            webhook_url        TEXT,                  -- delivery direct (optionnel)
            webhook_id         TEXT,                  -- ou webhook configuré (FK webhooks.id)
            enabled            INTEGER NOT NULL DEFAULT 1,
            cooldown_minutes   INTEGER NOT NULL DEFAULT 60,
            last_evaluated_at  TEXT,
            last_value         REAL,
            last_triggered_at  TEXT,
            created_at         TEXT NOT NULL,
            updated_at         TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_alert_rules_enabled ON alert_rules(enabled);
        CREATE INDEX IF NOT EXISTS idx_alert_rules_project ON alert_rules(project_id);
        CREATE INDEX IF NOT EXISTS idx_alert_rules_session ON alert_rules(target_session_id);

        CREATE TABLE IF NOT EXISTS alert_triggers (
            id            TEXT PRIMARY KEY,
            rule_id       TEXT NOT NULL,
            fired_at      TEXT NOT NULL,
            value         REAL,
            payload_json  TEXT,
            delivery_status TEXT,
            FOREIGN KEY (rule_id) REFERENCES alert_rules(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_alert_triggers_rule ON alert_triggers(rule_id, fired_at DESC);
        """
    )

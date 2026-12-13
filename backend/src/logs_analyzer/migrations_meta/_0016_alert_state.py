"""T-B-53 — État machine sur ``alert_rules``.

Ajoute la colonne ``last_state`` (``ok`` | ``firing``) pour distinguer les
transitions et émettre un event ``alert.resolved`` quand une règle qui
était en ``firing`` repasse sous le seuil.

Sans cette colonne, le service ne savait pas dire "le 5xx est retombé" et
le critère d'acceptance T-B-53 ("repasse OK quand metric retombe") n'était
pas couvert. Cooldown + last_triggered_at restent inchangés ; la colonne
est strictement additive (default ``'ok'``).
"""

from __future__ import annotations

import sqlite3

from logs_analyzer.db.dialect import column_exists
from logs_analyzer.sqlite_util import metadata_dialect


def up_sqlite(conn: sqlite3.Connection) -> None:
    # ``ADD COLUMN`` sans ``IF NOT EXISTS`` : idempotence via une
    # introspection de colonne dialect-aware (phase 4.4).
    if not column_exists(conn, "alert_rules", "last_state", metadata_dialect()):
        conn.execute("ALTER TABLE alert_rules ADD COLUMN last_state TEXT NOT NULL DEFAULT 'ok'")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_alert_rules_state ON alert_rules(last_state)")

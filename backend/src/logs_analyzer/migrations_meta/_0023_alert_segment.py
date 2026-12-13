"""Migration meta 0023 — alerte scopée segment (phase 6.4 étape 3).

Ajoute ``segment_id`` à ``alert_rules`` : une règle peut cibler un
segment nommé (« pic de 5xx SUR les pages /produit »). Le périmètre est
résolu à chaque évaluation depuis la table ``segments`` — modifier le
segment met à jour les alertes qui le référencent. Colonne additive
idempotente.
"""

from __future__ import annotations

import sqlite3

from logs_analyzer.db.dialect import column_exists
from logs_analyzer.sqlite_util import metadata_dialect


def up_sqlite(conn: sqlite3.Connection) -> None:
    if not column_exists(conn, "alert_rules", "segment_id", metadata_dialect()):
        conn.execute("ALTER TABLE alert_rules ADD COLUMN segment_id TEXT")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_alert_rules_segment ON alert_rules(segment_id)")

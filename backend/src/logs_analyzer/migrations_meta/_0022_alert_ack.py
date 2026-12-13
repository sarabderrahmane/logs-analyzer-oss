"""Migration meta 0022 — accusé de réception d'alerte (phase 6.4 étape 2).

Ajoute à ``alert_rules`` de quoi tracer un accusé de réception manuel :

- ``acked_at`` / ``acked_by`` : quand et par qui une alerte en cours a
  été prise en main. Tant qu'une règle est ``firing`` ET acquittée, le
  moteur SUPPRIME les re-notifications (silence jusqu'à résolution) —
  l'axe « suppression de bruit » de l'audit.
- ``resolved_at`` / ``resolved_by`` : résolution MANUELLE (forcer
  ``firing → ok`` sans attendre que la métrique repasse le seuil).

L'accusé est effacé automatiquement à toute transition ``firing → ok``
(résolution auto ou manuelle) : une nouvelle occurrence re-notifie.
Colonnes strictement additives (idempotent via ``PRAGMA table_info``).
"""

from __future__ import annotations

import sqlite3

from logs_analyzer.db.dialect import column_exists
from logs_analyzer.sqlite_util import metadata_dialect


def up_sqlite(conn: sqlite3.Connection) -> None:
    dialect = metadata_dialect()
    for col in ("acked_at", "acked_by", "resolved_at", "resolved_by"):
        if not column_exists(conn, "alert_rules", col, dialect):
            conn.execute(f"ALTER TABLE alert_rules ADD COLUMN {col} TEXT")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_alert_rules_acked ON alert_rules(acked_at)")

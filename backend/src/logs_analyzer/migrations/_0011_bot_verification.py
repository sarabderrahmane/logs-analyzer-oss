"""Migration 0011 — vérification bot tri-valuée (audit P1, phase 3.1).

Ajoute à ``log_hits`` :
- ``bot_verification`` : verified | spoofed | inconclusive | not_applicable.
- ``bot_verification_reason`` : code machine (``ip_in_official_range``,
  ``dns_timeout``, ``ptr_domain_mismatch``, ...).
- ``bot_verification_source`` : ip_range | fcrdns | none.
- ``bot_verified_at`` : date du check (NULL pour les hits migrés).

Backfill depuis les booléens existants. Les hits historiques marqués
``bot_spoofed`` l'ont potentiellement été à tort (timeout DNS → spoofed,
bug corrigé par cette phase) — la raison ``migrated_from_boolean_flags``
permet de les distinguer des verdicts rendus par le nouveau pipeline.
"""

from __future__ import annotations

import duckdb

_NEW_COLUMNS: tuple[tuple[str, str], ...] = (
    ("bot_verification", "VARCHAR"),
    ("bot_verification_reason", "VARCHAR"),
    ("bot_verification_source", "VARCHAR"),
    ("bot_verified_at", "TIMESTAMP"),
)


def up_duckdb(conn: duckdb.DuckDBPyConnection) -> None:
    existing = {
        row[0]
        for row in conn.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = 'log_hits'"
        ).fetchall()
    }
    added = False
    for name, ddl_type in _NEW_COLUMNS:
        if name not in existing:
            conn.execute(f"ALTER TABLE log_hits ADD COLUMN {name} {ddl_type};")
            added = True
    if not added:
        return
    conn.execute(
        """
        UPDATE log_hits
        SET bot_verification = CASE
                WHEN bot_verified THEN 'verified'
                WHEN bot_spoofed THEN 'spoofed'
                WHEN bot_family IN ('human', 'unknown') THEN 'not_applicable'
                ELSE 'inconclusive'
            END,
            bot_verification_reason = 'migrated_from_boolean_flags',
            bot_verification_source = CASE
                WHEN bot_verified OR bot_spoofed THEN 'legacy'
                ELSE 'none'
            END
        WHERE bot_verification IS NULL;
        """
    )

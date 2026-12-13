"""Migration 0012 — métriques externes par URL (phase 6.2 étape 1).

L'audit (écart Oncrawl) demande l'ingestion de données métier génériques
par URL (marge, conversions, position…) exploitables dans les analyses.

- ``url_metrics`` : format long (une ligne = URL × métrique), schéma
  stable quel que soit le CSV importé. ``value_num`` OU ``value_text``
  selon le type détecté à l'import.
- ``url_metric_defs`` : catalogue des métriques importées (type, nombre
  d'URLs, bornes) — consommé par l'UI et la documentation du SQL
  explorer.

La jointure avec ``log_hits`` se fait sur ``url_full_hash`` (même
canonicalisation path+query que l'ingestion des logs).
"""

from __future__ import annotations

import duckdb


def up_duckdb(conn: duckdb.DuckDBPyConnection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS url_metrics (
            url_full_hash UUID NOT NULL,
            url_path      VARCHAR NOT NULL,
            metric        VARCHAR NOT NULL,
            value_num     DOUBLE,
            value_text    VARCHAR,
            imported_at   TIMESTAMP NOT NULL
        );
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_url_metrics_metric ON url_metrics(metric);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_url_metrics_hash ON url_metrics(url_full_hash);")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS url_metric_defs (
            metric      VARCHAR PRIMARY KEY,
            kind        VARCHAR NOT NULL,   -- number | text
            urls        INTEGER NOT NULL,
            min_value   DOUBLE,
            max_value   DOUBLE,
            imported_at TIMESTAMP NOT NULL,
            source_file VARCHAR
        );
        """
    )

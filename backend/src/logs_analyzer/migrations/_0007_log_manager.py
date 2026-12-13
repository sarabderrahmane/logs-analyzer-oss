"""Migration 0007 — Log Manager (Phase D du plan Botify).

Stocke les métadonnées d'ingestion par session DuckDB :

- ``ingest_files`` : un enregistrement par fichier ingéré (taille, format,
  timezone, total_lines, parsed_hits, rejected_lines, duration, statut).
- ``ingest_parse_errors`` : échantillon limité des lignes rejetées
  (première erreur par ligne ; cap à 200 par fichier au niveau service).

Voir ``ingester.py`` pour le pipeline qui peuple ces tables.
"""

from __future__ import annotations

import duckdb


def up_duckdb(conn: duckdb.DuckDBPyConnection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS ingest_files (
            id                 UUID PRIMARY KEY,
            job_id             VARCHAR,
            file_name          VARCHAR NOT NULL,
            file_path          VARCHAR,
            size_bytes         UBIGINT,
            ingested_at        TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            duration_ms        UINTEGER,
            status             VARCHAR NOT NULL DEFAULT 'processing',
            error              VARCHAR,
            detected_format    VARCHAR,
            timezone_assumed   VARCHAR,
            total_lines        UBIGINT NOT NULL DEFAULT 0,
            parsed_hits        UBIGINT NOT NULL DEFAULT 0,
            rejected_lines     UBIGINT NOT NULL DEFAULT 0,
            window_start       TIMESTAMP,
            window_end         TIMESTAMP,
            bot_hits           UBIGINT NOT NULL DEFAULT 0,
            seo_visit_hits     UBIGINT NOT NULL DEFAULT 0,
            mode               VARCHAR
        );
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS ingest_parse_errors (
            ingest_file_id  UUID NOT NULL,
            line_number     UBIGINT NOT NULL,
            raw_line        VARCHAR,
            reason          VARCHAR,
            recorded_at     TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """
    )
    for ddl in (
        "CREATE INDEX IF NOT EXISTS idx_ingest_files_status ON ingest_files(status);",
        "CREATE INDEX IF NOT EXISTS idx_ingest_files_ingested ON ingest_files(ingested_at DESC);",
        "CREATE INDEX IF NOT EXISTS idx_parse_errors_file ON ingest_parse_errors(ingest_file_id);",
    ):
        conn.execute(ddl)

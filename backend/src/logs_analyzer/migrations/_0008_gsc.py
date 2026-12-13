"""Migration 0008 — Google Search Console (Phase E du plan Botify).

Stocke par session DuckDB un snapshot d'export GSC (CSV ou Excel) :

- ``gsc_imports`` : un row par import (source, type=pages|queries, counts).
- ``gsc_pages`` : URL + clicks/impressions/CTR/position (une ligne par page).
- ``gsc_queries`` : Query + clicks/impressions/CTR/position.

V1 : pas de page_queries (combo Page+Query) — l'export CSV standard ne le
contient pas. Sera ajouté quand on tirera l'API GSC ou CrawlObserver.

Le hash ``url_full_hash`` est calculé via ``storage.url_full_hash`` pour
joindre directement avec ``log_hits`` et ``crawl_pages``.
"""

from __future__ import annotations

import duckdb


def up_duckdb(conn: duckdb.DuckDBPyConnection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS gsc_imports (
            id            UUID PRIMARY KEY,
            source        VARCHAR NOT NULL,
            kind          VARCHAR NOT NULL,
            label         VARCHAR,
            file_name     VARCHAR,
            imported_at   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            row_count     UINTEGER NOT NULL DEFAULT 0,
            duration_ms   UINTEGER,
            warnings      VARCHAR
        );
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS gsc_pages (
            import_id      UUID NOT NULL,
            page_url       VARCHAR NOT NULL,
            url_path       VARCHAR NOT NULL,
            url_query      VARCHAR NOT NULL DEFAULT '',
            url_full_hash  UUID NOT NULL,
            clicks         UINTEGER NOT NULL DEFAULT 0,
            impressions    UINTEGER NOT NULL DEFAULT 0,
            ctr            DOUBLE,
            position       DOUBLE
        );
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS gsc_queries (
            import_id      UUID NOT NULL,
            query          VARCHAR NOT NULL,
            clicks         UINTEGER NOT NULL DEFAULT 0,
            impressions    UINTEGER NOT NULL DEFAULT 0,
            ctr            DOUBLE,
            position       DOUBLE
        );
        """
    )
    for ddl in (
        "CREATE INDEX IF NOT EXISTS idx_gsc_pages_import ON gsc_pages(import_id);",
        "CREATE INDEX IF NOT EXISTS idx_gsc_pages_hash ON gsc_pages(url_full_hash);",
        "CREATE INDEX IF NOT EXISTS idx_gsc_pages_clicks ON gsc_pages(clicks);",
        "CREATE INDEX IF NOT EXISTS idx_gsc_pages_imp ON gsc_pages(impressions);",
        "CREATE INDEX IF NOT EXISTS idx_gsc_queries_import ON gsc_queries(import_id);",
        "CREATE INDEX IF NOT EXISTS idx_gsc_queries_clicks ON gsc_queries(clicks);",
    ):
        conn.execute(ddl)

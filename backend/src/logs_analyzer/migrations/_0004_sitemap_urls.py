"""Migration 0004 — table DuckDB ``sitemap_urls`` (T-B-28).

Stocke par session les URLs présentes dans le sitemap (résultat d'un
``POST /sessions/{id}/sitemap`` avec URL ou upload XML). Sert ensuite
de jointure avec ``log_hits`` pour calculer la couverture (T-B-28),
le sitemap-lag (T-B-36), le time-to-discover (T-B-31).
"""

from __future__ import annotations

import duckdb


def up_duckdb(conn: duckdb.DuckDBPyConnection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS sitemap_urls (
            url_path        VARCHAR NOT NULL,
            url_query       VARCHAR NOT NULL DEFAULT '',
            url_full_hash   UUID NOT NULL,
            lastmod         TIMESTAMP,
            changefreq      VARCHAR,
            priority        DOUBLE,
            source_sitemap  VARCHAR NOT NULL,
            fetched_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """
    )
    for ddl in (
        "CREATE INDEX IF NOT EXISTS idx_sitemap_url ON sitemap_urls(url_full_hash);",
        "CREATE INDEX IF NOT EXISTS idx_sitemap_path ON sitemap_urls(url_path);",
    ):
        conn.execute(ddl)

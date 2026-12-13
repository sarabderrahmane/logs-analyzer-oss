"""Migration 0006 — tables d'import CrawlObserver (Phase A du plan Botify).

Stocke par session DuckDB un snapshot de crawl exporté depuis
CrawlObserver (`GET /api/sessions/{id}/export` → JSONL gzip). Permet le
croisement logs x crawl x sitemap sans dépendre de ClickHouse.

Tables :
- ``crawl_imports`` : un enregistrement par import (session externe + counts).
- ``crawl_pages`` : pages crawlées (signaux SEO).
- ``crawl_links`` : liens internes/externes.
- ``crawl_robots`` : robots.txt par host.
- ``crawl_sitemaps`` : sitemaps découverts.
- ``crawl_sitemap_urls`` : URLs des sitemaps (joinable via ``url_full_hash``).

Voir ``services/crawlobserver_import.py`` pour le format JSONL et
``aggregator_crawl.py`` pour les requêtes de croisement.
"""

from __future__ import annotations

import duckdb


def up_duckdb(conn: duckdb.DuckDBPyConnection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS crawl_imports (
            id                   UUID PRIMARY KEY,
            external_source      VARCHAR NOT NULL,
            external_session_id  VARCHAR,
            label                VARCHAR,
            imported_at          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            pages_count          UINTEGER NOT NULL DEFAULT 0,
            links_count          UINTEGER NOT NULL DEFAULT 0,
            robots_count         UINTEGER NOT NULL DEFAULT 0,
            sitemaps_count       UINTEGER NOT NULL DEFAULT 0,
            sitemap_urls_count   UINTEGER NOT NULL DEFAULT 0,
            warnings_count       UINTEGER NOT NULL DEFAULT 0,
            duration_ms          UINTEGER
        );
        """
    )

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS crawl_pages (
            import_id                 UUID NOT NULL,
            url                       VARCHAR NOT NULL,
            url_path                  VARCHAR NOT NULL,
            url_query                 VARCHAR NOT NULL DEFAULT '',
            url_full_hash             UUID NOT NULL,
            final_url                 VARCHAR,
            crawl_status              USMALLINT,
            content_type              VARCHAR,
            title                     VARCHAR,
            title_length              USMALLINT,
            canonical                 VARCHAR,
            canonical_is_self         BOOLEAN,
            is_indexable              BOOLEAN,
            index_reason              VARCHAR,
            meta_robots               VARCHAR,
            meta_description          VARCHAR,
            meta_desc_length          USMALLINT,
            h1_json                   VARCHAR,
            h2_json                   VARCHAR,
            word_count                UINTEGER,
            internal_links_out        UINTEGER,
            external_links_out        UINTEGER,
            images_count              UINTEGER,
            images_no_alt             UINTEGER,
            schema_types_json         VARCHAR,
            lang                      VARCHAR,
            og_title                  VARCHAR,
            og_description            VARCHAR,
            og_image                  VARCHAR,
            x_robots_tag              VARCHAR,
            content_encoding          VARCHAR,
            body_size                 UBIGINT,
            fetch_duration_ms         UINTEGER,
            depth                     USMALLINT,
            found_on                  VARCHAR,
            pagerank                  DOUBLE,
            error                     VARCHAR,
            crawled_at                TIMESTAMP
        );
        """
    )

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS crawl_links (
            import_id        UUID NOT NULL,
            source_url       VARCHAR NOT NULL,
            target_url       VARCHAR NOT NULL,
            source_url_hash  UUID NOT NULL,
            target_url_hash  UUID NOT NULL,
            anchor_text      VARCHAR,
            rel              VARCHAR,
            is_internal      BOOLEAN,
            tag              VARCHAR,
            crawled_at       TIMESTAMP
        );
        """
    )

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS crawl_robots (
            import_id    UUID NOT NULL,
            host         VARCHAR NOT NULL,
            status_code  USMALLINT,
            content      VARCHAR,
            fetched_at   TIMESTAMP
        );
        """
    )

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS crawl_sitemaps (
            import_id    UUID NOT NULL,
            url          VARCHAR NOT NULL,
            type         VARCHAR,
            url_count    UINTEGER,
            parent_url   VARCHAR,
            status_code  USMALLINT,
            fetched_at   TIMESTAMP
        );
        """
    )

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS crawl_sitemap_urls (
            import_id      UUID NOT NULL,
            sitemap_url    VARCHAR NOT NULL,
            loc            VARCHAR NOT NULL,
            url_path       VARCHAR NOT NULL,
            url_query      VARCHAR NOT NULL DEFAULT '',
            url_full_hash  UUID NOT NULL,
            lastmod        VARCHAR,
            changefreq     VARCHAR,
            priority       VARCHAR
        );
        """
    )

    for ddl in (
        "CREATE INDEX IF NOT EXISTS idx_crawl_pages_import ON crawl_pages(import_id);",
        "CREATE INDEX IF NOT EXISTS idx_crawl_pages_hash ON crawl_pages(url_full_hash);",
        "CREATE INDEX IF NOT EXISTS idx_crawl_pages_status ON crawl_pages(crawl_status);",
        "CREATE INDEX IF NOT EXISTS idx_crawl_pages_indexable ON crawl_pages(is_indexable);",
        "CREATE INDEX IF NOT EXISTS idx_crawl_pages_depth ON crawl_pages(depth);",
        "CREATE INDEX IF NOT EXISTS idx_crawl_pages_pagerank ON crawl_pages(pagerank);",
        "CREATE INDEX IF NOT EXISTS idx_crawl_links_import ON crawl_links(import_id);",
        "CREATE INDEX IF NOT EXISTS idx_crawl_links_source ON crawl_links(source_url_hash);",
        "CREATE INDEX IF NOT EXISTS idx_crawl_links_target ON crawl_links(target_url_hash);",
        "CREATE INDEX IF NOT EXISTS idx_crawl_robots_import ON crawl_robots(import_id);",
        "CREATE INDEX IF NOT EXISTS idx_crawl_sitemaps_import ON crawl_sitemaps(import_id);",
        "CREATE INDEX IF NOT EXISTS idx_crawl_sitemap_urls_import ON crawl_sitemap_urls(import_id);",
        "CREATE INDEX IF NOT EXISTS idx_crawl_sitemap_urls_hash ON crawl_sitemap_urls(url_full_hash);",
    ):
        conn.execute(ddl)

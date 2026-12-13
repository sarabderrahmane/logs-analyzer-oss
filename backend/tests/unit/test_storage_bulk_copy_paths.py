from __future__ import annotations

from datetime import UTC, datetime

from logs_analyzer import aggregator
from logs_analyzer.schema import LogHit
from logs_analyzer.services.sitemap_service import SitemapUrl
from logs_analyzer.storage import (
    enrich_with_pages,
    init_db,
    insert_hits,
    replace_sitemap_urls,
    session_db_connection,
)


def _hit(
    path: str,
    query: str = "",
    *,
    ts: datetime | None = None,
) -> LogHit:
    return LogHit(
        ts=ts or datetime(2026, 4, 10, 14, 0, 0, tzinfo=UTC),
        method="GET",
        url_path=path,
        url_query=query,
        status=200,
        client_ip="1.2.3.4",
        user_agent="agent/1.0",
    )


def test_enrich_with_pages_uses_bulk_copy_and_preserves_values(
    tmp_data_dir,
    session_factory,
) -> None:  # type: ignore[no-untyped-def]
    sid = session_factory()
    init_db(sid)
    insert_hits(sid, [_hit("/a"), _hit("/b", "page=2")])

    enriched = enrich_with_pages(
        sid,
        [
            {
                "url_path": "/a",
                "url_query": "",
                "page_template": "product",
                "page_indexable": True,
                "page_canonical_self": False,
                "page_depth": 0,
            },
            {
                "url_path": "/b",
                "url_query": "page=2",
                "page_template": "listing",
                "page_indexable": False,
                "page_canonical_self": True,
                "page_depth": 7,
            },
        ],
    )

    assert enriched == 2
    with session_db_connection(sid, read_only=True) as conn:
        rows = conn.execute(
            """
            SELECT url_path, page_template, page_indexable, page_canonical_self, page_depth
            FROM log_hits
            ORDER BY url_path
            """
        ).fetchall()

    assert rows == [
        ("/a", "product", True, False, 0),
        ("/b", "listing", False, True, 7),
    ]


def test_replace_sitemap_urls_uses_bulk_copy_and_preserves_query_lastmod(
    tmp_data_dir,
    session_factory,
) -> None:  # type: ignore[no-untyped-def]
    sid = session_factory()
    init_db(sid)

    count = replace_sitemap_urls(
        sid,
        [
            SitemapUrl(
                loc="https://example.com/a?ref=1",
                lastmod="2026-04-01T12:30:00Z",
                changefreq="daily",
                priority=0.8,
            ),
            SitemapUrl(
                loc="https://example.com/b",
                lastmod=None,
                changefreq=None,
                priority=None,
            ),
        ],
        source_sitemap="https://example.com/sitemap.xml",
    )

    assert count == 2
    with session_db_connection(sid, read_only=True) as conn:
        rows = conn.execute(
            """
            SELECT url_path, url_query, lastmod IS NOT NULL, changefreq, priority, source_sitemap
            FROM sitemap_urls
            ORDER BY url_path
            """
        ).fetchall()

    assert rows == [
        ("/a", "ref=1", True, "daily", 0.8, "https://example.com/sitemap.xml"),
        ("/b", "", False, None, None, "https://example.com/sitemap.xml"),
    ]


def test_stale_pages_uses_session_max_cte(
    tmp_data_dir,
    session_factory,
) -> None:  # type: ignore[no-untyped-def]
    sid = session_factory()
    init_db(sid)
    insert_hits(
        sid,
        [
            _hit("/old", ts=datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)),
            _hit("/fresh", ts=datetime(2026, 4, 10, 12, 0, 0, tzinfo=UTC)),
        ],
    )
    enrich_with_pages(
        sid,
        [
            {"url_path": "/old", "page_template": "article"},
            {"url_path": "/fresh", "page_template": "article"},
        ],
    )

    rows = aggregator.stale_pages(sid, bot_family="unknown", min_days_silent=30)

    assert [row["url_path"] for row in rows] == ["/old"]
    assert rows[0]["days_since"] >= 90

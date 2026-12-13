from __future__ import annotations

from datetime import UTC, datetime, timedelta

from logs_analyzer.insights.engine import default_patterns
from logs_analyzer.insights.patterns.crawl_quality_waste import CrawlQualityWastePattern
from logs_analyzer.insights.patterns.desindexation_risk import DesindexationRiskPattern
from logs_analyzer.insights.patterns.gsc_crawl_waste import GscCrawlWastePattern
from logs_analyzer.insights.patterns.gsc_no_crawl_opportunity import (
    GscNoCrawlOpportunityPattern,
)
from logs_analyzer.insights.patterns.spike_5xx import Spike5xxPattern
from logs_analyzer.schema import LogHit
from logs_analyzer.storage import init_db, insert_hits, session_db_connection, url_full_hash


def _hit(
    path: str,
    *,
    day: int = 0,
    family: str = "googlebot",
    status: int = 200,
) -> LogHit:
    return LogHit(
        ts=datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC) + timedelta(days=day),
        method="GET",
        url_path=path,
        url_query="",
        status=status,
        client_ip="1.2.3.4",
        user_agent="agent/1.0",
        bot_family=family,
        bot_verified=True,
    )


def test_desindexation_risk_pattern_flags_stale_googlebot_urls(
    tmp_data_dir,
    session_factory,
) -> None:  # type: ignore[no-untyped-def]
    sid = session_factory()
    init_db(sid)
    insert_hits(
        sid,
        [
            _hit("/old-a", day=0),
            _hit("/old-b", day=20),
            _hit("/fresh", day=190),
        ],
    )

    insights = DesindexationRiskPattern().detect(sid)

    assert len(insights) == 1
    insight = insights[0]
    assert insight.pattern == "desindexation_risk"
    assert insight.severity == "critical"
    assert insight.evidence["urls_at_risk"] == 2
    assert insight.evidence["worst_days_silent"] == 190
    assert [row["url_path"] for row in insight.evidence["sample_urls"]] == [
        "/old-a",
        "/old-b",
    ]


def test_desindexation_risk_pattern_ignores_fresh_sessions(
    tmp_data_dir,
    session_factory,
) -> None:  # type: ignore[no-untyped-def]
    sid = session_factory()
    init_db(sid)
    insert_hits(sid, [_hit("/fresh-a", day=0), _hit("/fresh-b", day=10)])

    assert DesindexationRiskPattern().detect(sid) == []


def test_default_patterns_include_desindexation_risk() -> None:
    names = {pattern.name for pattern in default_patterns()}

    assert "desindexation_risk" in names
    assert "gsc_no_crawl_opportunity" in names
    assert "gsc_crawl_waste" in names
    assert "crawl_quality_waste" in names


def test_spike_5xx_pattern_groups_by_hour_bucket(
    tmp_data_dir,
    session_factory,
) -> None:  # type: ignore[no-untyped-def]
    sid = session_factory()
    init_db(sid)
    hits = [_hit(f"/ok-{i}") for i in range(55)]
    hits.extend(_hit(f"/err-{i}", status=500) for i in range(5))
    insert_hits(sid, hits)

    insights = Spike5xxPattern().detect(sid)

    assert len(insights) == 1
    assert insights[0].pattern == "5xx_spike"
    assert insights[0].severity == "critical"
    assert insights[0].evidence["hits_5xx"] == 5


def test_gsc_no_crawl_opportunity_flags_visible_pages_without_googlebot(
    tmp_data_dir,
    session_factory,
) -> None:  # type: ignore[no-untyped-def]
    sid = session_factory()
    init_db(sid)
    insert_hits(sid, [_hit("/crawled", day=0)])
    with session_db_connection(sid) as conn:
        conn.execute(
            """
            INSERT INTO gsc_pages (
                import_id, page_url, url_path, url_query, url_full_hash,
                clicks, impressions, ctr, position
            )
            VALUES
                (uuid(), ?, ?, '', ?, 0, 1400, 0.0, 8.2),
                (uuid(), ?, ?, '', ?, 12, 900, 0.013, 5.1),
                (uuid(), ?, ?, '', ?, 20, 1000, 0.02, 4.4)
            """,
            (
                "https://example.com/opportunity-a",
                "/opportunity-a",
                str(url_full_hash("/opportunity-a", "")),
                "https://example.com/opportunity-b",
                "/opportunity-b",
                str(url_full_hash("/opportunity-b", "")),
                "https://example.com/crawled",
                "/crawled",
                str(url_full_hash("/crawled", "")),
            ),
        )

    insights = GscNoCrawlOpportunityPattern().detect(sid)

    assert len(insights) == 1
    insight = insights[0]
    assert insight.pattern == "gsc_no_crawl_opportunity"
    assert insight.severity == "critical"
    assert insight.evidence["pages_in_sample"] == 2
    assert insight.evidence["total_sample_impressions"] == 2300


def test_gsc_crawl_waste_flags_crawled_pages_without_clicks(
    tmp_data_dir,
    session_factory,
) -> None:  # type: ignore[no-untyped-def]
    sid = session_factory()
    init_db(sid)
    insert_hits(
        sid,
        [_hit("/waste", day=i) for i in range(12)] + [_hit("/valuable", day=i) for i in range(3)],
    )
    with session_db_connection(sid) as conn:
        conn.execute(
            """
            INSERT INTO gsc_pages (
                import_id, page_url, url_path, url_query, url_full_hash,
                clicks, impressions, ctr, position
            )
            VALUES
                (uuid(), ?, ?, '', ?, 0, 300, 0.0, 22.0),
                (uuid(), ?, ?, '', ?, 18, 1200, 0.015, 4.1)
            """,
            (
                "https://example.com/waste",
                "/waste",
                str(url_full_hash("/waste", "")),
                "https://example.com/valuable",
                "/valuable",
                str(url_full_hash("/valuable", "")),
            ),
        )

    insights = GscCrawlWastePattern().detect(sid)

    assert len(insights) == 1
    insight = insights[0]
    assert insight.pattern == "gsc_crawl_waste"
    assert insight.severity == "major"
    assert insight.evidence["wasted_hits"] == 12
    assert insight.evidence["pages_with_impressions"] == 1


def test_crawl_quality_waste_flags_non_indexable_and_canonical_pages(
    tmp_data_dir,
    session_factory,
) -> None:  # type: ignore[no-untyped-def]
    sid = session_factory()
    init_db(sid)
    insert_hits(
        sid,
        [_hit("/noindex", day=i) for i in range(8)]
        + [_hit("/canonicalized", day=i) for i in range(6)]
        + [_hit("/server-error", day=i) for i in range(4)],
    )
    with session_db_connection(sid) as conn:
        conn.execute(
            """
            INSERT INTO crawl_pages (
                import_id, url, url_path, url_query, url_full_hash,
                crawl_status, canonical, canonical_is_self,
                is_indexable, index_reason, depth, pagerank
            )
            VALUES
                (uuid(), ?, ?, '', ?, 200, NULL, TRUE, FALSE, 'noindex', 2, 0.2),
                (uuid(), ?, ?, '', ?, 200, ?, FALSE, TRUE, NULL, 1, 0.4),
                (uuid(), ?, ?, '', ?, 500, NULL, TRUE, FALSE, 'server_error', 3, 0.1)
            """,
            (
                "https://example.com/noindex",
                "/noindex",
                str(url_full_hash("/noindex", "")),
                "https://example.com/canonicalized",
                "/canonicalized",
                str(url_full_hash("/canonicalized", "")),
                "https://example.com/canonical-target",
                "https://example.com/server-error",
                "/server-error",
                str(url_full_hash("/server-error", "")),
            ),
        )

    insights = CrawlQualityWastePattern().detect(sid)
    by_category = {insight.evidence["category"]: insight for insight in insights}

    assert by_category["non_indexable"].evidence["hits"] == 12
    assert by_category["canonical_non_self"].evidence["hits"] == 6
    assert by_category["crawl_status"].evidence["hits"] == 4

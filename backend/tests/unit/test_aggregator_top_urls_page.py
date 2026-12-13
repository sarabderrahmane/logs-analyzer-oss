from __future__ import annotations

from datetime import UTC, datetime, timedelta

from logs_analyzer import aggregator
from logs_analyzer.schema import LogHit
from logs_analyzer.services.analytics_cache import (
    get_dashboard_summary,
    refresh_dashboard_summary,
)
from logs_analyzer.storage import init_db, insert_hits


def _hit(path: str, *, day: int = 0, family: str = "googlebot") -> LogHit:
    return LogHit(
        ts=datetime(2026, 4, 1, 12, 0, 0, tzinfo=UTC) + timedelta(days=day),
        method="GET",
        url_path=path,
        url_query="",
        status=200,
        client_ip="1.2.3.4",
        user_agent="agent/1.0",
        bot_family=family,
        bot_verified=True,
    )


def test_top_crawled_urls_page_returns_items_and_total(
    tmp_data_dir,
    session_factory,
) -> None:  # type: ignore[no-untyped-def]
    sid = session_factory()
    init_db(sid)
    insert_hits(
        sid,
        [
            _hit("/a", day=0),
            _hit("/a", day=1),
            _hit("/b", day=0),
            _hit("/c", day=0),
            _hit("/human", family="human"),
        ],
    )

    rows, total = aggregator.top_crawled_urls_page(sid, limit=2, offset=0)

    assert total == 3
    assert [row["url_path"] for row in rows] == ["/a", "/b"]
    assert rows[0]["hits"] == 2
    assert rows[0]["days_crawled"] == 2


def test_top_crawled_urls_page_preserves_total_when_offset_is_empty(
    tmp_data_dir,
    session_factory,
) -> None:  # type: ignore[no-untyped-def]
    sid = session_factory()
    init_db(sid)
    insert_hits(sid, [_hit("/a"), _hit("/b")])

    rows, total = aggregator.top_crawled_urls_page(sid, limit=10, offset=50)

    assert rows == []
    assert total == 2


def test_top_crawled_urls_page_applies_url_filters(
    tmp_data_dir,
    session_factory,
) -> None:  # type: ignore[no-untyped-def]
    sid = session_factory()
    init_db(sid)
    insert_hits(sid, [_hit("/produits/a"), _hit("/blog/a")])

    rows, total = aggregator.top_crawled_urls_page(
        sid,
        url_filters_clause="url_path LIKE ?",
        url_filters_params=["/produits/%"],
    )

    assert total == 1
    assert [row["url_path"] for row in rows] == ["/produits/a"]


def test_dashboard_summary_groups_dashboard_widgets(
    tmp_data_dir,
    session_factory,
) -> None:  # type: ignore[no-untyped-def]
    sid = session_factory()
    init_db(sid)
    insert_hits(
        sid,
        [
            _hit("/a", day=0),
            _hit("/a", day=1),
            _hit("/b", day=0),
            _hit("/human", family="human"),
        ],
    )

    summary = aggregator.dashboard_summary(sid)

    assert summary["bots"][0]["bot_family"] == "googlebot"
    assert summary["bots"][0]["hits"] == 3
    assert summary["waste"]["total"] == 3
    assert [row["day"] for row in summary["timeline"]] == ["2026-04-01", "2026-04-02"]
    assert summary["frequency"]["bucket_1_to_7"] == 2
    assert [row["url_path"] for row in summary["top_urls"]] == ["/a", "/b"]


def test_dashboard_summary_cache_round_trip(
    tmp_data_dir,
    session_factory,
) -> None:  # type: ignore[no-untyped-def]
    sid = session_factory()
    init_db(sid)
    insert_hits(sid, [_hit("/a"), _hit("/b")])

    assert get_dashboard_summary(sid) is None
    refreshed = refresh_dashboard_summary(sid)
    cached = get_dashboard_summary(sid)

    assert cached == refreshed
    assert cached is not None
    assert [row["url_path"] for row in cached["top_urls"]] == ["/a", "/b"]


def test_pages_at_desindex_risk_page_returns_items_and_total(
    tmp_data_dir,
    session_factory,
) -> None:  # type: ignore[no-untyped-def]
    sid = session_factory()
    init_db(sid)
    insert_hits(
        sid,
        [
            _hit("/old-a", day=0),
            _hit("/old-b", day=10),
            _hit("/fresh", day=150),
        ],
    )

    rows, total = aggregator.pages_at_desindex_risk_page(
        sid,
        days_threshold=100,
        limit=1,
        offset=0,
    )

    assert total == 2
    assert [row["url_path"] for row in rows] == ["/old-a"]
    assert rows[0]["days_silent"] == 150


def test_pages_at_desindex_risk_page_preserves_total_when_offset_is_empty(
    tmp_data_dir,
    session_factory,
) -> None:  # type: ignore[no-untyped-def]
    sid = session_factory()
    init_db(sid)
    insert_hits(sid, [_hit("/old", day=0), _hit("/fresh", day=150)])

    rows, total = aggregator.pages_at_desindex_risk_page(
        sid,
        days_threshold=100,
        limit=10,
        offset=50,
    )

    assert rows == []
    assert total == 1

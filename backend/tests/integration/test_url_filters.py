"""T-B-29 — filtres URL (glob / regex / section) sur les endpoints listants."""

from __future__ import annotations

import csv
import io
from pathlib import Path

from fastapi.testclient import TestClient

from logs_analyzer.storage import session_db_connection


def _create_processed_session(client: TestClient, logs_dir: Path) -> str:
    res = client.post(
        "/api/v1/sessions",
        json={"label": "L", "site_url": "https://example.com"},
    )
    sid = res.json()["id"]
    log_content = (logs_dir / "apache_combined_sample.log").read_bytes()
    upload = client.post(
        f"/api/v1/sessions/{sid}/upload",
        files={"file": ("x.log", io.BytesIO(log_content), "text/plain")},
    )
    assert upload.status_code == 202
    return sid


def _enrich_product_rows(session_id: str) -> None:
    with session_db_connection(session_id) as conn:
        conn.execute(
            """
            UPDATE log_hits
            SET page_template = 'product',
                page_depth = 2,
                bot_subtype = 'smartphone',
                page_indexable = TRUE
            WHERE url_path LIKE '/produits%'
            """
        )


def test_top_urls_filtered_by_glob(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/top-urls?url_glob=/produits/%25")
    assert res.status_code == 200
    body = res.json()
    for row in body["items"]:
        assert row["url_path"].startswith("/produits/")


def test_top_urls_filtered_by_section(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/top-urls?section=produits")
    assert res.status_code == 200
    for row in res.json()["items"]:
        assert row["url_path"].startswith("/produits")


def test_top_urls_filtered_by_regex(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(
        f"/api/v1/sessions/{sid}/top-urls?url_regex=^/produits/.+$",
    )
    assert res.status_code == 200
    for row in res.json()["items"]:
        assert row["url_path"].startswith("/produits/")


def test_url_regex_invalid_returns_422(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/top-urls?url_regex=([)+")
    assert res.status_code == 422


def test_url_regex_too_nested_returns_422(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    deep = "(" * 13 + "a" + ")" * 13
    res = client.get(f"/api/v1/sessions/{sid}/top-urls?url_regex={deep}")
    assert res.status_code == 422


def test_section_invalid_chars_returns_422(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/top-urls?section=blog,DROP%20TABLE")
    assert res.status_code == 422


def test_glob_combined_with_bot_family(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(
        f"/api/v1/sessions/{sid}/top-urls?bot_family=googlebot&url_glob=/produits/%25",
    )
    assert res.status_code == 200
    for row in res.json()["items"]:
        assert row["url_path"].startswith("/produits/")


def test_top_urls_filtered_by_status(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(
        f"/api/v1/sessions/{sid}/top-urls?bot_family=googlebot&status_min=300",
    )
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 1
    assert body["items"][0]["url_path"] == "/produits/chaussures-running"


def test_segment_summary_respects_filters(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(
        f"/api/v1/sessions/{sid}/segment-summary?bot_family=googlebot&section=produits",
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["total_hits"] == 3
    assert body["unique_urls"] == 2
    assert body["googlebot_hits"] == 3
    assert body["status"]["http_2xx"] == 2
    assert body["status"]["http_3xx"] == 1


def test_status_codes_respects_segment_filters(
    client: TestClient,
    logs_fixtures_dir: Path,
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(
        f"/api/v1/sessions/{sid}/status-codes?bot_family=googlebot&section=produits&status_min=300",
    )
    assert res.status_code == 200, res.text
    assert res.json() == {"301": 1}


def test_status_code_matrix_respects_segment_filters(
    client: TestClient,
    logs_fixtures_dir: Path,
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(
        f"/api/v1/sessions/{sid}/status-code-matrix?bot_family=googlebot&section=produits&status_min=300",
    )
    assert res.status_code == 200, res.text
    cells = res.json()["cells"]
    assert {cell["code"] for cell in cells} == {"3xx", "301"}
    assert {cell["count"] for cell in cells} == {1}


def test_timeline_respects_segment_filters(
    client: TestClient,
    logs_fixtures_dir: Path,
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(
        f"/api/v1/sessions/{sid}/timeline?bot_family=googlebot&section=produits&status_min=300",
    )
    assert res.status_code == 200, res.text
    assert sum(row["hits"] for row in res.json()) == 1


def test_frequency_respects_segment_filters(
    client: TestClient,
    logs_fixtures_dir: Path,
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(
        f"/api/v1/sessions/{sid}/frequency?bot_family=googlebot&section=produits",
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert sum(body.values()) == 2


def test_bots_respects_segment_filters(
    client: TestClient,
    logs_fixtures_dir: Path,
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(
        f"/api/v1/sessions/{sid}/bots?bot_family=googlebot&section=produits",
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert len(body) == 1
    assert body[0]["bot_family"] == "googlebot"
    assert body[0]["hits"] == 3


def test_waste_respects_segment_filters(
    client: TestClient,
    logs_fixtures_dir: Path,
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(
        f"/api/v1/sessions/{sid}/waste?bot_family=googlebot&section=produits&status_min=300",
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["total"] == 1
    assert body["hits_3xx"] == 1


def test_days_since_crawl_respects_segment_filters(
    client: TestClient,
    logs_fixtures_dir: Path,
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(
        f"/api/v1/sessions/{sid}/days-since-crawl-histogram?bot_family=googlebot&section=produits",
    )
    assert res.status_code == 200, res.text
    assert sum(bucket["count"] for bucket in res.json()["buckets"]) == 2


def test_active_pages_count_respects_segment_filters(
    client: TestClient,
    logs_fixtures_dir: Path,
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    active = client.get(
        f"/api/v1/sessions/{sid}/active-pages?status=active&count_only=true&section=produits&bot_family=googlebot",
    )
    inactive = client.get(
        f"/api/v1/sessions/{sid}/active-pages?status=inactive&count_only=true&section=produits&bot_family=googlebot",
    )
    assert active.status_code == 200, active.text
    assert inactive.status_code == 200, inactive.text
    assert active.json() == {"count": 0}
    assert inactive.json() == {"count": 2}


def test_discovery_funnel_respects_segment_filters(
    client: TestClient,
    logs_fixtures_dir: Path,
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(
        f"/api/v1/sessions/{sid}/discovery-funnel?bot_family=googlebot&section=produits&status_min=300",
    )
    assert res.status_code == 200, res.text
    stages = {stage["name"]: stage["count"] for stage in res.json()["stages"]}
    assert stages["crawled_by_googlebot"] == 1
    assert stages["responded_2xx"] == 0


def test_crawl_ratio_by_template_respects_segment_filters(
    client: TestClient,
    logs_fixtures_dir: Path,
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    _enrich_product_rows(sid)
    res = client.get(
        f"/api/v1/sessions/{sid}/crawl-ratio-by-template?bot_family=googlebot&section=produits&status_min=300",
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["enrich_done"] is True
    assert body["rows"] == [
        {
            "template": "product",
            "total_urls_known": 2,
            "urls_crawled": 1,
            "ratio_crawled": 0.5,
            "hits_googlebot": 1,
        }
    ]


def test_mobile_desktop_by_template_respects_segment_filters(
    client: TestClient,
    logs_fixtures_dir: Path,
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    _enrich_product_rows(sid)
    res = client.get(
        f"/api/v1/sessions/{sid}/mobile-desktop-by-template?bot_family=googlebot&section=produits",
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["enrich_done"] is True
    assert body["templates"][0]["template"] == "product"
    assert body["templates"][0]["mobile_hits"] == 3


def test_depth_frequency_respects_segment_filters(
    client: TestClient,
    logs_fixtures_dir: Path,
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    _enrich_product_rows(sid)
    res = client.get(
        f"/api/v1/sessions/{sid}/depth-frequency?bot_family=googlebot&section=produits",
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["rows"] == [
        {
            "depth": 2,
            "urls": 2,
            "hits": 3,
            "avg_hits_per_url": 1.5,
        }
    ]


def test_sample_hits_filtered_by_section(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(
        f"/api/v1/sessions/{sid}/sample-hits?section=produits&limit=200",
    )
    assert res.status_code == 200
    for hit in res.json():
        assert hit["url_path"].startswith("/produits")


def test_by_template_filtered_by_regex(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(
        f"/api/v1/sessions/{sid}/by-template?url_regex=^/blog/.*$",
    )
    assert res.status_code == 200


def test_by_template_export_respects_segment_filters(
    client: TestClient,
    logs_fixtures_dir: Path,
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    _enrich_product_rows(sid)
    res = client.get(
        f"/api/v1/sessions/{sid}/by-template?section=produits&status_min=300&format=csv",
    )
    assert res.status_code == 200, res.text
    rows = list(csv.DictReader(io.StringIO(res.text)))
    assert len(rows) == 1
    assert rows[0]["template"] == "product"
    assert rows[0]["urls"] == "1"
    assert rows[0]["hits"] == "1"


def test_no_filter_unchanged_response_shape(client: TestClient, logs_fixtures_dir: Path) -> None:
    """Garantit la rétrocompat : sans filtres, la réponse a le même shape."""
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/top-urls")
    assert res.status_code == 200
    body = res.json()
    assert "items" in body and "total" in body


def test_dashboard_summary_response_shape(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/dashboard-summary")
    assert res.status_code == 200
    body = res.json()
    assert {"bots", "waste", "timeline", "frequency", "top_urls"} <= set(body)
    assert isinstance(body["top_urls"], list)
    assert "bucket_1_to_7" in body["frequency"]

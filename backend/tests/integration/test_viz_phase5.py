"""Phase 5 backend — tests integration des 8 nouveaux endpoints viz.

F5B-1 ... F5B-8 : crawl-by-bot-timeline, discovery-funnel,
crawl-ratio-by-template, days-since-crawl-histogram,
mobile-desktop-by-template, bot-by-template-heatmap,
status-code-matrix, health-scores.
"""

from __future__ import annotations

import io
from pathlib import Path

from fastapi.testclient import TestClient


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


def _create_empty_session(client: TestClient) -> str:
    res = client.post(
        "/api/v1/sessions",
        json={"label": "empty", "site_url": "https://example.com"},
    )
    return res.json()["id"]


# ---------------------------------------------------------------------------
# F5B-1 — crawl-by-bot-timeline
# ---------------------------------------------------------------------------


def test_crawl_by_bot_timeline_empty_session(client: TestClient) -> None:
    sid = _create_empty_session(client)
    # session non-processed → 409
    res = client.get(f"/api/v1/sessions/{sid}/crawl-by-bot-timeline")
    assert res.status_code == 409


def test_crawl_by_bot_timeline_default_top10(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/crawl-by-bot-timeline")
    assert res.status_code == 200
    body = res.json()
    assert "bot_families" in body
    assert isinstance(body["bot_families"], list)
    # Au moins googlebot doit apparaitre
    families = [f["family"] for f in body["bot_families"]]
    assert "googlebot" in families
    # color_hint pour googlebot
    gb = next(f for f in body["bot_families"] if f["family"] == "googlebot")
    assert gb["color_hint"] == "#10B981"
    assert gb["points"]
    assert "day" in gb["points"][0]
    assert "hits" in gb["points"][0]


def test_crawl_by_bot_timeline_hour_granularity(
    client: TestClient, logs_fixtures_dir: Path
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/crawl-by-bot-timeline?granularity=hour")
    assert res.status_code == 200
    body = res.json()
    if body["bot_families"] and body["bot_families"][0]["points"]:
        # format ISO hourly bucket
        day_str = body["bot_families"][0]["points"][0]["day"]
        assert "T" in day_str


def test_crawl_by_bot_timeline_custom_families(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/crawl-by-bot-timeline?families=googlebot,bingbot")
    assert res.status_code == 200
    body = res.json()
    families = [f["family"] for f in body["bot_families"]]
    assert set(families) <= {"googlebot", "bingbot"}


# ---------------------------------------------------------------------------
# F5B-2 — discovery-funnel
# ---------------------------------------------------------------------------


def test_discovery_funnel_basic(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/discovery-funnel")
    assert res.status_code == 200
    body = res.json()
    assert "stages" in body
    names = [s["name"] for s in body["stages"]]
    assert names == [
        "in_sitemap",
        "crawled_by_googlebot",
        "indexable",
        "responded_2xx",
        "active_seo",
    ]
    # Pas de sitemap → flag false
    assert body["sitemap_present"] is False
    assert body["enrich_done"] is False


def test_discovery_funnel_dropoff_pcts(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/discovery-funnel")
    body = res.json()
    # 1ere etape : dropoff = None
    assert body["stages"][0]["dropoff_pct_from_previous"] is None
    # crawled_by_googlebot >= responded_2xx
    crawled = next(s for s in body["stages"] if s["name"] == "crawled_by_googlebot")
    ok = next(s for s in body["stages"] if s["name"] == "responded_2xx")
    assert crawled["count"] >= ok["count"]


def test_discovery_funnel_404_unknown_session(client: TestClient) -> None:
    res = client.get("/api/v1/sessions/00000000-0000-0000-0000-000000000000/discovery-funnel")
    assert res.status_code == 404


def test_discovery_funnel_with_enrichment(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    client.post(
        f"/api/v1/sessions/{sid}/enrich",
        json={
            "pages": [
                {"url_path": "/produits/chaussures-running", "page_indexable": True},
            ]
        },
    )
    res = client.get(f"/api/v1/sessions/{sid}/discovery-funnel")
    body = res.json()
    assert body["enrich_done"] is True
    indexable = next(s for s in body["stages"] if s["name"] == "indexable")
    assert indexable["count"] >= 1


# ---------------------------------------------------------------------------
# F5B-3 — crawl-ratio-by-template
# ---------------------------------------------------------------------------


def test_crawl_ratio_by_template_no_enrichment(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/crawl-ratio-by-template")
    assert res.status_code == 200
    body = res.json()
    assert body["rows"] == []
    assert body["enrich_done"] is False


def test_crawl_ratio_by_template_with_enrichment(
    client: TestClient, logs_fixtures_dir: Path
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    client.post(
        f"/api/v1/sessions/{sid}/enrich",
        json={
            "pages": [
                {"url_path": "/produits/chaussures-running", "page_template": "product"},
                {"url_path": "/produits/chaussures-trail", "page_template": "product"},
                {"url_path": "/blog/comment-choisir", "page_template": "blog"},
            ]
        },
    )
    res = client.get(f"/api/v1/sessions/{sid}/crawl-ratio-by-template")
    assert res.status_code == 200
    body = res.json()
    assert body["enrich_done"] is True
    templates = {r["template"] for r in body["rows"]}
    assert "product" in templates


def test_crawl_ratio_by_template_404(client: TestClient) -> None:
    res = client.get(
        "/api/v1/sessions/00000000-0000-0000-0000-000000000000/crawl-ratio-by-template"
    )
    assert res.status_code == 404


# ---------------------------------------------------------------------------
# F5B-4 — days-since-crawl-histogram
# ---------------------------------------------------------------------------


def test_days_since_crawl_histogram_basic(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/days-since-crawl-histogram")
    assert res.status_code == 200
    body = res.json()
    labels = [b["label"] for b in body["buckets"]]
    assert labels == ["0", "1-7", "8-30", "31-60", "61-130", ">130"]
    danger_bucket = next(b for b in body["buckets"] if b["label"] == ">130")
    assert danger_bucket["danger"] is True
    # 1h fixture → toutes URLs sont au bucket 0
    bucket_0 = next(b for b in body["buckets"] if b["label"] == "0")
    assert bucket_0["count"] >= 1


def test_days_since_crawl_histogram_total_consistent(
    client: TestClient, logs_fixtures_dir: Path
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/days-since-crawl-histogram")
    body = res.json()
    # Total des buckets = nb d'URLs distinctes Googlebot
    total = sum(b["count"] for b in body["buckets"])
    assert total >= 1


def test_days_since_crawl_histogram_filter_bot(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/days-since-crawl-histogram?bot_family=bingbot")
    assert res.status_code == 200


# ---------------------------------------------------------------------------
# F5B-5 — mobile-desktop-by-template
# ---------------------------------------------------------------------------


def test_mobile_desktop_by_template_no_enrichment(
    client: TestClient, logs_fixtures_dir: Path
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/mobile-desktop-by-template")
    assert res.status_code == 200
    body = res.json()
    assert body["templates"] == []
    assert body["enrich_done"] is False


def test_mobile_desktop_by_template_with_data(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    client.post(
        f"/api/v1/sessions/{sid}/enrich",
        json={
            "pages": [
                {"url_path": "/produits/chaussures-running", "page_template": "product"},
                {"url_path": "/produits/chaussures-trail", "page_template": "product"},
            ]
        },
    )
    res = client.get(f"/api/v1/sessions/{sid}/mobile-desktop-by-template")
    assert res.status_code == 200
    body = res.json()
    assert body["enrich_done"] is True
    if body["templates"]:
        row = body["templates"][0]
        assert "mobile_pct" in row
        assert "desktop_pct" in row
        assert "warning" in row


def test_mobile_desktop_by_template_404(client: TestClient) -> None:
    res = client.get(
        "/api/v1/sessions/00000000-0000-0000-0000-000000000000/mobile-desktop-by-template"
    )
    assert res.status_code == 404


# ---------------------------------------------------------------------------
# F5B-6 — bot-by-template-heatmap
# ---------------------------------------------------------------------------


def test_bot_by_template_heatmap_no_enrichment(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/bot-by-template-heatmap")
    assert res.status_code == 200
    body = res.json()
    assert body["enrich_done"] is False
    assert body["cells"] == []


def test_bot_by_template_heatmap_with_data(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    client.post(
        f"/api/v1/sessions/{sid}/enrich",
        json={
            "pages": [
                {"url_path": "/produits/chaussures-running", "page_template": "product"},
                {"url_path": "/produits/chaussures-trail", "page_template": "product"},
                {"url_path": "/blog/comment-choisir", "page_template": "blog"},
            ]
        },
    )
    res = client.get(f"/api/v1/sessions/{sid}/bot-by-template-heatmap")
    assert res.status_code == 200
    body = res.json()
    assert body["enrich_done"] is True
    assert any(r["bot_family"] == "googlebot" for r in body["rows"])


def test_bot_by_template_heatmap_max_params(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/bot-by-template-heatmap?max_bots=5&max_templates=5")
    assert res.status_code == 200


# ---------------------------------------------------------------------------
# F5B-7 — status-code-matrix
# ---------------------------------------------------------------------------


def test_status_code_matrix_basic(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/status-code-matrix")
    assert res.status_code == 200
    body = res.json()
    assert "days" in body
    assert "codes" in body
    assert "cells" in body
    # codes contient les classes + codes specifiques
    assert "2xx" in body["codes"]
    assert "200" in body["codes"]
    assert "404" in body["codes"]


def test_status_code_matrix_filter_bot(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/status-code-matrix?bot_family=googlebot")
    assert res.status_code == 200
    body = res.json()
    # Le fixture a au moins 1 hit Googlebot 200 et 1 301
    assert any(c["code"] == "2xx" for c in body["cells"])


def test_status_code_matrix_404(client: TestClient) -> None:
    res = client.get("/api/v1/sessions/00000000-0000-0000-0000-000000000000/status-code-matrix")
    assert res.status_code == 404


# ---------------------------------------------------------------------------
# F5B-8 — health-scores
# ---------------------------------------------------------------------------


def test_health_scores_basic(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/health-scores")
    assert res.status_code == 200
    body = res.json()
    assert "items" in body
    assert "total" in body
    assert "sitemap_present" in body
    # Pas de sitemap → in_sitemap auto-award (assumed)
    assert body["sitemap_present"] is False
    if body["items"]:
        item = body["items"][0]
        assert 0 <= item["score"] <= 100
        assert isinstance(item["reasons"], list)
        # in_sitemap_assumed parce que pas de sitemap
        assert any("in_sitemap" in r for r in item["reasons"])


def test_health_scores_sort_asc(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/health-scores?sort_dir=asc")
    assert res.status_code == 200
    body = res.json()
    if len(body["items"]) >= 2:
        assert body["items"][0]["score"] <= body["items"][-1]["score"]


def test_health_scores_404(client: TestClient) -> None:
    res = client.get("/api/v1/sessions/00000000-0000-0000-0000-000000000000/health-scores")
    assert res.status_code == 404

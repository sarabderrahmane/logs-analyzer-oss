"""Phase 3 EXT + T-B-47/48 — endpoints Botify-grade."""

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


# EXT-1 ----------------------------------------------------------------------


def test_desindexation_risk_default_threshold(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/desindexation-risk")
    assert res.status_code == 200
    body = res.json()
    assert "items" in body
    assert "total" in body
    # Le fixture est sur 1h → personne >130j silent
    assert body["total"] == 0


def test_desindexation_risk_low_threshold(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/desindexation-risk?days=1")
    # All URLs hit max once mais window_end == window_start (1 day), donc days_silent = 0
    assert res.status_code == 200


def test_desindexation_risk_invalid_days_422(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/desindexation-risk?days=0")
    assert res.status_code == 422


# EXT-2 ----------------------------------------------------------------------


def test_cache_hits_summary(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/cache-hits")
    assert res.status_code == 200
    body = res.json()
    assert "by_family" in body
    assert "timeline" in body
    # Le fixture n'a pas de 304 → vide
    assert body["by_family"] == []
    assert body["timeline"] == []


def test_cache_hits_with_filter(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/cache-hits?bot_family=googlebot")
    assert res.status_code == 200


# EXT-3 ----------------------------------------------------------------------


def test_active_pages_default(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/active-pages")
    assert res.status_code == 200
    # Le fixture n'a aucun referer SEO → 0 actives
    assert res.json() == []


def test_active_pages_inactive(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/active-pages?status=inactive")
    assert res.status_code == 200
    body = res.json()
    # Tous les URLs bot-hits sans referer SEO → inactives
    assert len(body) >= 1


def test_active_pages_invalid_status_422(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/active-pages?status=other")
    assert res.status_code == 422


# EXT-6 ----------------------------------------------------------------------


def test_depth_frequency_no_depth_data(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/depth-frequency")
    assert res.status_code == 200
    body = res.json()
    # Le fixture n'a pas de page_depth (pas d'enrich) → vide
    assert body["rows"] == []
    assert body["three_clicks_warning"] is False


def test_depth_frequency_with_enrichment(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    # Enrich avec quelques URLs depth
    client.post(
        f"/api/v1/sessions/{sid}/enrich",
        json={
            "pages": [
                {"url_path": "/produits/chaussures-running", "page_depth": 1},
                {"url_path": "/blog/comment-choisir", "page_depth": 2},
                {"url_path": "/admin/secret", "page_depth": 5},
            ]
        },
    )
    res = client.get(f"/api/v1/sessions/{sid}/depth-frequency")
    assert res.status_code == 200
    body = res.json()
    depths = {r["depth"] for r in body["rows"]}
    assert 1 in depths or 2 in depths


# T-B-47 heatmap -------------------------------------------------------------


def test_heatmap_hours(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/heatmap-hours")
    assert res.status_code == 200
    cells = res.json()
    assert isinstance(cells, list)
    if cells:
        cell = cells[0]
        assert 0 <= cell["dow"] <= 6
        assert 0 <= cell["hour"] <= 23
        assert cell["hits"] > 0


def test_heatmap_hours_filtered(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/heatmap-hours?bot_family=googlebot")
    assert res.status_code == 200
    for cell in res.json():
        assert cell["hits"] > 0


# T-B-48 url-param-patterns --------------------------------------------------


def test_url_param_patterns_empty_for_simple_fixture(
    client: TestClient, logs_fixtures_dir: Path
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/url-param-patterns?min_occurrences=1")
    assert res.status_code == 200
    # Le fixture n'a pas de query string → vide
    assert res.json() == []


def test_url_param_patterns_invalid_limit(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/url-param-patterns?limit=10000")
    assert res.status_code == 422

"""Integration tests for /api/v1/sessions/{id}/gsc/* (Phase E)."""

from __future__ import annotations

import io
from pathlib import Path

from fastapi.testclient import TestClient


def _gsc_pages_csv() -> bytes:
    """CSV aligné avec les URLs touchées par googlebot dans le sample apache."""
    return (
        b"Page,Clicks,Impressions,CTR,Position\n"
        b"https://example.com/produits/chaussures-running,15,500,3.0%,4.5\n"
        # Pas de hit Googlebot mais grosse impression → no-crawl
        b"https://example.com/blog/article-jamais-crawle,0,800,0%,12.0\n"
        # Crawlée par Googlebot mais 0 clic
        b"https://example.com/admin/secret,0,0,0%,0\n"
    )


def _gsc_queries_csv() -> bytes:
    return (
        b"Query,Clicks,Impressions,CTR,Position\n"
        b"chaussures running,30,500,6.0%,3.5\n"
        b"trail,5,80,6.25%,8.0\n"
    )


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


def test_import_pages_endpoint(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.post(
        f"/api/v1/sessions/{sid}/gsc/import?label=run1",
        files={"file": ("gsc.csv", io.BytesIO(_gsc_pages_csv()), "text/csv")},
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["kind"] == "pages"
    assert body["rows"] == 3
    assert body["import_id"]

    listing = client.get(f"/api/v1/sessions/{sid}/gsc/imports").json()
    assert len(listing) == 1
    assert listing[0]["row_count"] == 3


def test_import_queries_endpoint(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.post(
        f"/api/v1/sessions/{sid}/gsc/import",
        files={"file": ("gsc-q.csv", io.BytesIO(_gsc_queries_csv()), "text/csv")},
    )
    assert res.status_code == 201
    assert res.json()["kind"] == "queries"

    top = client.get(f"/api/v1/sessions/{sid}/gsc/top-queries").json()
    assert len(top) == 2
    assert top[0]["query"] == "chaussures running"
    assert top[0]["clicks"] == 30


def test_import_invalid_csv_returns_422(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.post(
        f"/api/v1/sessions/{sid}/gsc/import",
        files={"file": ("bad.csv", io.BytesIO(b"foo,bar\n1,2\n"), "text/csv")},
    )
    assert res.status_code == 422


def test_overlap_with_logs_only(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    client.post(
        f"/api/v1/sessions/{sid}/gsc/import",
        files={"file": ("gsc.csv", io.BytesIO(_gsc_pages_csv()), "text/csv")},
    )
    res = client.get(f"/api/v1/sessions/{sid}/gsc/overlap?bot_family=googlebot")
    assert res.status_code == 200
    body = res.json()
    assert body["gsc_total"] == 3
    # /produits/chaussures-running et /admin/secret sont dans logs Googlebot
    assert body["gsc_and_logs"] >= 2
    # Sans crawl_pages, gsc_and_crawl = 0
    assert body["gsc_and_crawl"] == 0


def test_pages_no_crawl_endpoint(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    client.post(
        f"/api/v1/sessions/{sid}/gsc/import",
        files={"file": ("gsc.csv", io.BytesIO(_gsc_pages_csv()), "text/csv")},
    )
    res = client.get(
        f"/api/v1/sessions/{sid}/gsc/pages-no-crawl?bot_family=googlebot&min_impressions=10"
    )
    assert res.status_code == 200
    rows = res.json()
    urls = [r["page_url"] for r in rows]
    # /blog/article-jamais-crawle (800 impressions, pas dans logs Googlebot)
    assert any("article-jamais-crawle" in u for u in urls)


def test_pages_no_clicks_endpoint(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    client.post(
        f"/api/v1/sessions/{sid}/gsc/import",
        files={"file": ("gsc.csv", io.BytesIO(_gsc_pages_csv()), "text/csv")},
    )
    res = client.get(f"/api/v1/sessions/{sid}/gsc/pages-no-clicks?bot_family=googlebot")
    assert res.status_code == 200
    rows = res.json()
    # /admin/secret est crawlée par Googlebot, 0 clic GSC
    urls = [r["url"] for r in rows]
    assert any("/admin/secret" in u for u in urls)


def test_high_pr_low_impressions_empty_without_crawl(
    client: TestClient, logs_fixtures_dir: Path
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    client.post(
        f"/api/v1/sessions/{sid}/gsc/import",
        files={"file": ("gsc.csv", io.BytesIO(_gsc_pages_csv()), "text/csv")},
    )
    res = client.get(f"/api/v1/sessions/{sid}/gsc/high-pr-low-impressions")
    assert res.status_code == 200
    # Pas de crawl_pages → liste vide
    assert res.json() == []


def test_seo_impact_summary(client: TestClient, logs_fixtures_dir: Path) -> None:
    """T-B-51 — l'endpoint /seo-impact resume logs x GSC en un appel.

    Le sample fixture contient des hits Googlebot sur plusieurs URLs ;
    seul ``/produits/chaussures-running`` a des clics dans le CSV GSC
    (15 clicks, 500 impressions). ``/admin/secret`` est crawlee mais
    sans clic — c'est exactement le "wasted crawl" cible par T-B-51.
    """
    sid = _create_processed_session(client, logs_fixtures_dir)
    client.post(
        f"/api/v1/sessions/{sid}/gsc/import",
        files={"file": ("gsc.csv", io.BytesIO(_gsc_pages_csv()), "text/csv")},
    )

    res = client.get(f"/api/v1/sessions/{sid}/gsc/seo-impact?bot_family=googlebot")
    assert res.status_code == 200, res.text
    body = res.json()

    # Au moins une URL crawlee par googlebot dans la fixture.
    assert body["bot_urls"] > 0
    assert body["bot_hits"] > 0
    # Le wasted crawl ratio est borne [0,1] et non-null des qu'il y a des URLs.
    assert body["wasted_crawl_ratio"] is not None
    assert 0.0 <= body["wasted_crawl_ratio"] <= 1.0
    # /produits/chaussures-running apporte 15 clics, donc le total est >= 15
    # uniquement si cette URL est aussi crawlee par Googlebot dans le sample.
    # Sinon c'est 0 (l'URL n'est pas dans bot_urls). On verifie juste la
    # coherence : urls_with_clicks + wasted_crawl_urls == bot_urls.
    assert body["urls_with_clicks"] + body["wasted_crawl_urls"] == body["bot_urls"]


def test_seo_impact_summary_empty_session(client: TestClient) -> None:
    """Session sans upload : l'endpoint renvoie un payload zero-fill avec
    ``wasted_crawl_ratio=None`` (et non 0.0 ou un 500)."""
    res = client.post(
        "/api/v1/sessions",
        json={"label": "empty", "site_url": "https://example.com"},
    )
    sid = res.json()["id"]
    res = client.get(f"/api/v1/sessions/{sid}/gsc/seo-impact")
    assert res.status_code == 200
    body = res.json()
    assert body["bot_urls"] == 0
    assert body["wasted_crawl_ratio"] is None
    assert body["total_clicks"] == 0

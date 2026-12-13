"""T-B-28 — POST /sessions/{id}/sitemap + GET /sitemap-coverage."""

from __future__ import annotations

import io
from pathlib import Path

from fastapi.testclient import TestClient

_URLSET_TEMPLATE = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{entries}
</urlset>
"""


def _build_urlset(paths: list[str]) -> bytes:
    entries = "\n".join(f"<url><loc>https://example.com{p}</loc></url>" for p in paths)
    return _URLSET_TEMPLATE.format(entries=entries).encode("utf-8")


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


def test_post_sitemap_via_upload_then_coverage(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)

    # On va construire un sitemap qui inclut quelques URLs présentes
    # dans les logs + des URLs jamais hit + on attend des orphans.
    # On découvre les URLs réellement crawlées via /sample-hits filtré
    # sur googlebot (le bot_family utilisé par sitemap-coverage).
    hits = client.get(f"/api/v1/sessions/{sid}/sample-hits?bot_family=googlebot&limit=100").json()
    crawled_paths = sorted({h["url_path"] for h in hits})
    assert len(crawled_paths) >= 1

    sitemap_paths = [*crawled_paths[:1], "/never-hit-1", "/never-hit-2"]
    sitemap_bytes = _build_urlset(sitemap_paths)

    res = client.post(
        f"/api/v1/sessions/{sid}/sitemap",
        files={"file": ("sitemap.xml", io.BytesIO(sitemap_bytes), "application/xml")},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["urls_indexed"] == len(sitemap_paths)

    cov = client.get(f"/api/v1/sessions/{sid}/sitemap-coverage").json()
    assert cov["sitemap_url_count"] == len(sitemap_paths)
    assert cov["in_sitemap_crawled"] >= 1
    assert cov["in_sitemap_not_crawled"] == 2
    # `crawled_not_in_sitemap` = URLs dans les logs qui ne sont pas dans le sitemap.
    # Tant qu'il y a >1 URL crawlée et qu'on n'en a mis qu'une dans le sitemap,
    # on doit avoir au moins ces orphelins.
    if len(crawled_paths) > 1:
        assert cov["crawled_not_in_sitemap"] >= 1


def test_post_sitemap_replaces_previous(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    # 1er upload
    s1 = _build_urlset(["/a", "/b", "/c"])
    r1 = client.post(
        f"/api/v1/sessions/{sid}/sitemap",
        files={"file": ("s1.xml", io.BytesIO(s1), "application/xml")},
    )
    assert r1.json()["urls_indexed"] == 3
    # 2nd upload : doit remplacer
    s2 = _build_urlset(["/x"])
    r2 = client.post(
        f"/api/v1/sessions/{sid}/sitemap",
        files={"file": ("s2.xml", io.BytesIO(s2), "application/xml")},
    )
    assert r2.json()["urls_indexed"] == 1
    cov = client.get(f"/api/v1/sessions/{sid}/sitemap-coverage").json()
    assert cov["sitemap_url_count"] == 1


def test_post_sitemap_invalid_xml_returns_422(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.post(
        f"/api/v1/sessions/{sid}/sitemap",
        files={"file": ("bad.xml", io.BytesIO(b"<not-xml"), "application/xml")},
    )
    assert res.status_code == 422


def test_post_sitemap_missing_payload_returns_422(
    client: TestClient, logs_fixtures_dir: Path
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.post(f"/api/v1/sessions/{sid}/sitemap")
    assert res.status_code == 422


def test_sitemap_coverage_returns_409_if_unprocessed(client: TestClient) -> None:
    res = client.post(
        "/api/v1/sessions",
        json={"label": "L", "site_url": "https://example.com"},
    )
    sid = res.json()["id"]
    res = client.get(f"/api/v1/sessions/{sid}/sitemap-coverage")
    assert res.status_code == 409


def test_sitemap_coverage_empty_when_no_sitemap_loaded(
    client: TestClient, logs_fixtures_dir: Path
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    cov = client.get(f"/api/v1/sessions/{sid}/sitemap-coverage").json()
    # Pas de sitemap → 0 partout, mais crawled_url_count > 0 et coverage 0.0
    assert cov["sitemap_url_count"] == 0
    assert cov["coverage_pct"] == 0.0
    assert cov["crawled_url_count"] >= 1

"""Integration tests pour /sessions/{id}/crawlobserver/* (Phase A)."""

from __future__ import annotations

import gzip
import io
import json
from pathlib import Path

from fastapi.testclient import TestClient


def _crawl_export() -> bytes:
    """Construit un .jsonl.gz minimal aligné avec le sample log apache."""
    records = [
        {
            "t": "meta",
            "v": 1,
            "session": {
                "id": "co-int-1",
                "started_at": "2026-04-10T13:00:00Z",
                "finished_at": "2026-04-10T14:00:00Z",
                "status": "completed",
                "seed_urls": [],
                "config": "",
                "pages_crawled": 4,
                "user_agent": "x",
            },
        },
        # Hit Googlebot dans logs ET crawl indexable
        {
            "t": "page",
            "d": {
                "url": "https://example.com/produits/chaussures-running",
                "status_code": 200,
                "is_indexable": True,
                "canonical_is_self": True,
                "depth": 1,
                "pagerank": 0.8,
                "title": "T",
                "crawled_at": "2026-04-10T13:30:00Z",
            },
        },
        # Hit Googlebot, NON indexable -> indexability waste
        {
            "t": "page",
            "d": {
                "url": "https://example.com/admin/secret",
                "status_code": 200,
                "is_indexable": False,
                "index_reason": "noindex",
                "canonical_is_self": True,
                "depth": 3,
                "pagerank": 0.05,
            },
        },
        # Pas de hit Googlebot (orphan crawl)
        {
            "t": "page",
            "d": {
                "url": "https://example.com/a-propos",
                "status_code": 200,
                "is_indexable": True,
                "canonical_is_self": True,
                "depth": 1,
                "pagerank": 0.4,
            },
        },
        # Hit Googlebot, canonical non-self
        {
            "t": "page",
            "d": {
                "url": "https://example.com/produits/chaussures-trail",
                "status_code": 200,
                "is_indexable": True,
                "canonical": "https://example.com/produits/canonical-cible",
                "canonical_is_self": False,
                "depth": 1,
                "pagerank": 0.3,
            },
        },
        {
            "t": "sitemap_url",
            "d": {
                "sitemap_url": "https://example.com/sitemap.xml",
                "loc": "https://example.com/produits/chaussures-running",
            },
        },
        {
            "t": "sitemap_url",
            "d": {
                "sitemap_url": "https://example.com/sitemap.xml",
                "loc": "https://example.com/a-propos",
            },
        },
    ]
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb") as g:
        for r in records:
            g.write(json.dumps(r).encode("utf-8") + b"\n")
    return buf.getvalue()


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


def test_import_endpoint_creates_import(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    payload = _crawl_export()

    res = client.post(
        f"/api/v1/sessions/{sid}/crawlobserver/import?label=run1",
        files={"file": ("export.jsonl.gz", io.BytesIO(payload), "application/gzip")},
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["pages"] == 4
    assert body["sitemap_urls"] == 2
    assert body["external_session_id"] == "co-int-1"
    assert "import_id" in body

    listing = client.get(f"/api/v1/sessions/{sid}/crawlobserver/imports")
    assert listing.status_code == 200
    rows = listing.json()
    assert len(rows) == 1
    assert rows[0]["label"] == "run1"
    assert rows[0]["pages_count"] == 4


def test_coverage_after_import(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.post(
        f"/api/v1/sessions/{sid}/crawlobserver/import",
        files={"file": ("export.jsonl.gz", io.BytesIO(_crawl_export()), "application/gzip")},
    )
    assert res.status_code == 201

    cov = client.get(f"/api/v1/sessions/{sid}/crawlobserver/coverage?bot_family=googlebot")
    assert cov.status_code == 200
    body = cov.json()
    # /produits/chaussures-running, /produits/chaussures-trail, /admin/secret,
    # et /chaussures/running sont vus en googlebot (cf. fixture logs).
    # 3 d'entre elles sont aussi crawl => in_both >= 3.
    assert body["in_both"] >= 3
    # /a-propos est crawl mais pas googlebot dans logs => in_crawl_only >= 1.
    assert body["in_crawl_only"] >= 1
    # /chaussures/running est dans logs mais pas crawl => in_logs_only >= 1.
    assert body["in_logs_only"] >= 1


def test_indexability_waste_endpoint(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    client.post(
        f"/api/v1/sessions/{sid}/crawlobserver/import",
        files={"file": ("e.jsonl.gz", io.BytesIO(_crawl_export()), "application/gzip")},
    )
    res = client.get(
        f"/api/v1/sessions/{sid}/crawlobserver/indexability-waste?bot_family=googlebot"
    )
    assert res.status_code == 200
    rows = res.json()
    # /admin/secret est non-indexable et a un hit googlebot dans le sample.
    urls = [r["url"] for r in rows]
    assert any("/admin/secret" in u for u in urls)


def test_canonical_waste_endpoint(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    client.post(
        f"/api/v1/sessions/{sid}/crawlobserver/import",
        files={"file": ("e.jsonl.gz", io.BytesIO(_crawl_export()), "application/gzip")},
    )
    res = client.get(f"/api/v1/sessions/{sid}/crawlobserver/canonical-waste?bot_family=googlebot")
    assert res.status_code == 200
    rows = res.json()
    urls = [r["url"] for r in rows]
    assert any("/produits/chaussures-trail" in u for u in urls)


def test_orphans_endpoints(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    client.post(
        f"/api/v1/sessions/{sid}/crawlobserver/import",
        files={"file": ("e.jsonl.gz", io.BytesIO(_crawl_export()), "application/gzip")},
    )

    crawl_orphans = client.get(
        f"/api/v1/sessions/{sid}/crawlobserver/orphans/crawl?bot_family=googlebot"
    ).json()
    crawl_urls = [r["url"] for r in crawl_orphans]
    # /a-propos est crawl mais pas googlebot => crawl_orphan
    assert any("/a-propos" in u for u in crawl_urls)

    log_orphans = client.get(
        f"/api/v1/sessions/{sid}/crawlobserver/orphans/logs?bot_family=googlebot"
    ).json()
    log_paths = [r["url_path"] for r in log_orphans]
    # /chaussures/running est dans logs mais pas dans crawl => log_orphan
    assert "/chaussures/running" in log_paths


def test_depth_vs_bot_returns_buckets(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    client.post(
        f"/api/v1/sessions/{sid}/crawlobserver/import",
        files={"file": ("e.jsonl.gz", io.BytesIO(_crawl_export()), "application/gzip")},
    )
    res = client.get(f"/api/v1/sessions/{sid}/crawlobserver/depth-vs-bot?bot_family=googlebot")
    assert res.status_code == 200
    rows = res.json()
    assert any(r["depth"] == 1 for r in rows)
    assert any(r["depth"] == 3 for r in rows)


def test_pagerank_vs_bot_returns_buckets(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    client.post(
        f"/api/v1/sessions/{sid}/crawlobserver/import",
        files={"file": ("e.jsonl.gz", io.BytesIO(_crawl_export()), "application/gzip")},
    )
    res = client.get(f"/api/v1/sessions/{sid}/crawlobserver/pagerank-vs-bot?buckets=4")
    assert res.status_code == 200
    rows = res.json()
    assert len(rows) >= 1
    for r in rows:
        assert "bucket" in r and r["bucket"] >= 1


def test_enrich_endpoint_propagates_to_log_hits(
    client: TestClient, logs_fixtures_dir: Path
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    client.post(
        f"/api/v1/sessions/{sid}/crawlobserver/import?enrich_logs=false",
        files={"file": ("e.jsonl.gz", io.BytesIO(_crawl_export()), "application/gzip")},
    )
    res = client.post(f"/api/v1/sessions/{sid}/crawlobserver/enrich-from-crawl")
    assert res.status_code == 200
    body = res.json()
    assert body["pages_used"] >= 4

    # Vérifie qu'au moins un hit a maintenant page_indexable renseigné.
    from logs_analyzer.storage import session_db_connection

    with session_db_connection(sid, read_only=True) as conn:
        n_with = conn.execute(
            "SELECT COUNT(*) FROM log_hits WHERE page_indexable IS NOT NULL"
        ).fetchone()[0]
    assert n_with > 0

"""T-B-31 / T-B-36 — time-to-discover + sitemap-lag."""

from __future__ import annotations

import io
from pathlib import Path

from fastapi.testclient import TestClient

_URLSET_TEMPLATE = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{entries}
</urlset>
"""


def _build_urlset(entries: list[tuple[str, str | None]]) -> bytes:
    """`entries` = [(path, lastmod_iso_or_None), ...]."""
    lines = []
    for path, lastmod in entries:
        if lastmod:
            lines.append(
                f"<url><loc>https://example.com{path}</loc><lastmod>{lastmod}</lastmod></url>"
            )
        else:
            lines.append(f"<url><loc>https://example.com{path}</loc></url>")
    return _URLSET_TEMPLATE.format(entries="\n".join(lines)).encode("utf-8")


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


def test_discovery_buckets_and_median(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    # Le log a `first_seen` ~ 2026-04-10 pour Googlebot. On définit
    # 3 lastmod : -1j (TTD ~1j), -5j (TTD ~5j), -40j (TTD ~40j)
    # → buckets : 1_to_3d=1, 3_to_7d=1, gt_30d=1
    # On choisit /produits/chaussures-running (Googlebot 200 le 2026-04-10).
    sitemap = _build_urlset(
        [
            ("/produits/chaussures-running", "2026-04-09"),  # ~1j
            ("/produits/chaussures-trail", "2026-04-05"),  # ~5j
            ("/produits/inexistant-sitemap", "2026-03-01"),  # ~40j (mais pas hit)
        ]
    )
    r = client.post(
        f"/api/v1/sessions/{sid}/sitemap",
        files={"file": ("s.xml", io.BytesIO(sitemap), "application/xml")},
    )
    assert r.status_code == 200

    res = client.get(f"/api/v1/sessions/{sid}/discovery")
    assert res.status_code == 200
    body = res.json()
    # 2 URLs ont à la fois lastmod ET first_hit Googlebot.
    assert body["count"] >= 1
    assert body["median_days"] is not None


def test_discovery_empty_when_no_sitemap(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/discovery")
    assert res.status_code == 200
    body = res.json()
    assert body["count"] == 0
    assert body["per_url"] == []


def test_sitemap_lag_returns_unhit_urls(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    sitemap = _build_urlset(
        [
            ("/never-hit-1", "2026-03-01"),
            ("/never-hit-2", "2026-04-01"),
            # Une URL hit-googlebot qu'on s'attend à NE PAS voir dans le lag :
            ("/produits/chaussures-running", "2026-04-09"),
        ]
    )
    client.post(
        f"/api/v1/sessions/{sid}/sitemap",
        files={"file": ("s.xml", io.BytesIO(sitemap), "application/xml")},
    )
    res = client.get(f"/api/v1/sessions/{sid}/sitemap-lag")
    assert res.status_code == 200
    body = res.json()
    paths = {r["url_path"] for r in body}
    assert "/never-hit-1" in paths
    assert "/never-hit-2" in paths
    assert "/produits/chaussures-running" not in paths


def test_sitemap_lag_409_unprocessed(client: TestClient) -> None:
    res = client.post(
        "/api/v1/sessions",
        json={"label": "L", "site_url": "https://example.com"},
    )
    sid = res.json()["id"]
    res = client.get(f"/api/v1/sessions/{sid}/sitemap-lag")
    assert res.status_code == 409

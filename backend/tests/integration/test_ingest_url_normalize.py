"""EXT-4 — vérifie que l'ingest applique normalize_url_query."""

from __future__ import annotations

import io

from fastapi.testclient import TestClient


def _craft_log_with_utm() -> bytes:
    return (
        b'66.249.66.1 - - [10/Apr/2026:13:55:36 +0000] "GET /p?utm_source=newsletter&page=2 HTTP/1.1" '
        b'200 100 "-" "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"\n'
    )


def test_ingest_strips_tracking_params(client: TestClient) -> None:
    res = client.post(
        "/api/v1/sessions",
        json={"label": "L", "site_url": "https://example.com"},
    )
    sid = res.json()["id"]
    upload = client.post(
        f"/api/v1/sessions/{sid}/upload",
        files={"file": ("x.log", io.BytesIO(_craft_log_with_utm()), "text/plain")},
    )
    assert upload.status_code == 202

    # Inspecter via sample-hits
    sh = client.get(f"/api/v1/sessions/{sid}/sample-hits")
    assert sh.status_code == 200
    body = sh.json()
    assert body
    # url_query ne doit plus contenir utm_source
    queries = [h["url_query"] for h in body]
    for q in queries:
        assert "utm_source" not in (q or "")
    # Mais "page=2" doit subsister
    assert any("page=2" in (q or "") for q in queries)

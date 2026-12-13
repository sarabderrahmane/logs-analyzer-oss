"""Phase 5.2 étape 3 — overrides timezone / unité TTFB par upload.

L'utilisateur choisit dans le wizard ; l'ingestion applique de bout en
bout (endpoint → task Celery eager → ingester → stream_parse).
"""

from __future__ import annotations

from fastapi.testclient import TestClient

# 2 lignes SANS offset (le fuseau override s'applique) et TTFB entier
# ambigu : "2" = 2 s si l'utilisateur force l'unité seconds (%T).
_NAIVE_LOG = (
    '1.2.3.4 - - [15/Jan/2026:14:00:00] "GET /a HTTP/1.1" 200 100 "-" "ua" 2\n'
    '1.2.3.4 - - [15/Jul/2026:14:00:00] "GET /b HTTP/1.1" 200 100 "-" "ua" 3\n'
)


def _create_session(client: TestClient) -> str:
    res = client.post(
        "/api/v1/sessions",
        json={"label": "overrides", "site_url": "https://example.com"},
    )
    assert res.status_code == 201
    return str(res.json()["id"])


def _upload(client: TestClient, sid: str, query: str = "") -> None:
    res = client.post(
        f"/api/v1/sessions/{sid}/upload?mode=replace{query}",
        files={"file": ("access.log", _NAIVE_LOG.encode(), "text/plain")},
    )
    assert res.status_code == 202, res.text


def test_upload_with_timezone_and_unit_overrides(client: TestClient) -> None:
    sid = _create_session(client)
    _upload(client, sid, "&timezone=Europe/Paris&response_time_unit=s")

    hits = client.get(f"/api/v1/sessions/{sid}/sample-hits?limit=10").json()
    assert len(hits) == 2
    by_url = {h["url_path"]: h for h in hits}
    # DST appliqué par ligne : 14:00 CET (janvier) → 13:00 UTC,
    # 14:00 CEST (juillet) → 12:00 UTC.
    assert by_url["/a"]["ts"].startswith("2026-01-15 13:00:00")
    assert by_url["/b"]["ts"].startswith("2026-07-15 12:00:00")
    # Unité forcée seconds : "2" → 2000 ms (l'auto aurait donné 2 µs → 0 ms).
    assert by_url["/a"]["response_time_ms"] == 2000
    assert by_url["/b"]["response_time_ms"] == 3000


def test_upload_without_overrides_uses_server_defaults(client: TestClient) -> None:
    sid = _create_session(client)
    _upload(client, sid)

    hits = client.get(f"/api/v1/sessions/{sid}/sample-hits?limit=10").json()
    by_url = {h["url_path"]: h for h in hits}
    # DEFAULT_LOG_TIMEZONE=UTC (fixtures) : heure murale conservée.
    assert by_url["/a"]["ts"].startswith("2026-01-15 14:00:00")
    # Unité auto : entier = µs → 2 µs ≈ 0 ms.
    assert by_url["/a"]["response_time_ms"] == 0


def test_upload_rejects_invalid_timezone(client: TestClient) -> None:
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/upload?timezone=Mars/Olympus",
        files={"file": ("access.log", _NAIVE_LOG.encode(), "text/plain")},
    )
    assert res.status_code == 422
    assert "Mars/Olympus" in res.json()["message"]


def test_upload_rejects_invalid_unit(client: TestClient) -> None:
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/upload?response_time_unit=fortnights",
        files={"file": ("access.log", _NAIVE_LOG.encode(), "text/plain")},
    )
    assert res.status_code == 422


def test_override_recorded_in_ingest_files(client: TestClient) -> None:
    """La traçabilité log-manager enregistre le fuseau réellement appliqué."""
    sid = _create_session(client)
    _upload(client, sid, "&timezone=%2B02:00")

    res = client.get(f"/api/v1/sessions/{sid}/log-manager")
    assert res.status_code == 200, res.text
    files = res.json()
    items = files.get("files") or files.get("items") or files
    assert items, "au moins un ingest_file attendu"
    assert items[0]["timezone_assumed"] == "+02:00"

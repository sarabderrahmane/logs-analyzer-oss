"""T-B-24 — GET /api/sessions/{id}/sample-hits."""

from __future__ import annotations

import io
from pathlib import Path

from fastapi.testclient import TestClient


def _create_processed_session(client: TestClient, logs_dir: Path) -> str:
    """Crée une session + ingest synchrone (mode eager)."""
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
    # Mode eager → l'ingest s'est terminé synchrone
    return sid


def test_sample_hits_basic(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/sample-hits?limit=5")
    assert res.status_code == 200
    body = res.json()
    assert isinstance(body, list)
    assert len(body) <= 5
    if body:
        first = body[0]
        # Champs attendus du schéma SampleHitRow
        for key in ("ts", "method", "url_path", "status", "client_ip"):
            assert key in first


def test_sample_hits_filters_by_status_range(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(
        f"/api/v1/sessions/{sid}/sample-hits?status_min=200&status_max=299&limit=20",
    )
    assert res.status_code == 200
    body = res.json()
    for hit in body:
        assert 200 <= hit["status"] <= 299


def test_sample_hits_filters_by_bot_family(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(
        f"/api/v1/sessions/{sid}/sample-hits?bot_family=googlebot&limit=20",
    )
    assert res.status_code == 200
    for hit in res.json():
        assert hit["bot_family"] == "googlebot"


def test_sample_hits_url_glob(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    # `/%` matche toutes les URLs commençant par `/`
    res = client.get(
        f"/api/v1/sessions/{sid}/sample-hits?url_glob=/%25&limit=3",
    )
    assert res.status_code == 200
    for hit in res.json():
        assert hit["url_path"].startswith("/")


def test_sample_hits_rejects_limit_zero(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/sample-hits?limit=0")
    assert res.status_code == 422


def test_sample_hits_caps_limit_at_1000(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/sample-hits?limit=1001")
    assert res.status_code == 422


def test_sample_hits_rejects_status_out_of_range(
    client: TestClient, logs_fixtures_dir: Path
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/sample-hits?status_min=99")
    assert res.status_code == 422


def test_sample_hits_returns_409_on_unprocessed(client: TestClient) -> None:
    res = client.post(
        "/api/v1/sessions",
        json={"label": "L", "site_url": "https://x"},
    )
    sid = res.json()["id"]
    res2 = client.get(f"/api/v1/sessions/{sid}/sample-hits")
    assert res2.status_code == 409
    assert res2.json()["code"] == "session_not_processed"


# ---------------------------------------------------------------------------
# T-B-54 — filtre ?host= sur les endpoints listants
# ---------------------------------------------------------------------------


def _multi_vhost_apache_log() -> bytes:
    """2 vhosts (shop / blog) dans le même fichier Apache combined."""
    return (
        b"shop.example.com 1.2.3.4 - - [10/Apr/2026:14:00:00 +0000] "
        b'"GET /produit/a HTTP/1.1" 200 100 "-" "Googlebot/2.1"\n'
        b"shop.example.com 1.2.3.4 - - [10/Apr/2026:14:01:00 +0000] "
        b'"GET /produit/b HTTP/1.1" 200 100 "-" "Googlebot/2.1"\n'
        b"blog.example.com 1.2.3.4 - - [10/Apr/2026:14:02:00 +0000] "
        b'"GET /article/x HTTP/1.1" 200 100 "-" "Googlebot/2.1"\n'
        b"blog.example.com 1.2.3.4 - - [10/Apr/2026:14:03:00 +0000] "
        b'"GET /article/y HTTP/1.1" 200 100 "-" "Googlebot/2.1"\n'
        b"blog.example.com 1.2.3.4 - - [10/Apr/2026:14:04:00 +0000] "
        b'"GET /article/z HTTP/1.1" 200 100 "-" "Googlebot/2.1"\n'
    )


def _upload_multi_vhost(client: TestClient) -> str:
    res = client.post(
        "/api/v1/sessions",
        json={"label": "multi", "site_url": "https://example.com"},
    )
    sid = res.json()["id"]
    upload = client.post(
        f"/api/v1/sessions/{sid}/upload",
        files={"file": ("multi.log", io.BytesIO(_multi_vhost_apache_log()), "text/plain")},
    )
    assert upload.status_code == 202, upload.text
    return sid


def test_sample_hits_no_host_filter_returns_all_vhosts(client: TestClient) -> None:
    """Sans ?host=, on voit les hits des deux vhosts (5 lignes au total)."""
    sid = _upload_multi_vhost(client)
    res = client.get(f"/api/v1/sessions/{sid}/sample-hits?limit=20")
    assert res.status_code == 200
    body = res.json()
    paths = {h["url_path"] for h in body}
    assert {"/produit/a", "/produit/b"} <= paths
    assert {"/article/x", "/article/y", "/article/z"} <= paths


def test_sample_hits_filters_by_host(client: TestClient) -> None:
    """``?host=shop.example.com`` ne retourne que les URLs du vhost shop."""
    sid = _upload_multi_vhost(client)
    res = client.get(
        f"/api/v1/sessions/{sid}/sample-hits?host=shop.example.com&limit=20",
    )
    assert res.status_code == 200
    body = res.json()
    assert len(body) == 2
    assert all(h["url_path"].startswith("/produit/") for h in body)

    res2 = client.get(
        f"/api/v1/sessions/{sid}/sample-hits?host=blog.example.com&limit=20",
    )
    assert res2.status_code == 200
    body2 = res2.json()
    assert len(body2) == 3
    assert all(h["url_path"].startswith("/article/") for h in body2)


def test_sample_hits_unknown_host_returns_empty(client: TestClient) -> None:
    """Filtre sur un vhost absent → résultat vide, pas d'erreur."""
    sid = _upload_multi_vhost(client)
    res = client.get(
        f"/api/v1/sessions/{sid}/sample-hits?host=never.example.com&limit=20",
    )
    assert res.status_code == 200
    assert res.json() == []

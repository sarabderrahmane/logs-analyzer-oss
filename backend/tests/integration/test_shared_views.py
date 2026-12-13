"""Phase 5.7 — liens courts de partage de vues (shared_views)."""

from __future__ import annotations

import sqlite3

from fastapi.testclient import TestClient

from logs_analyzer.config import metadata_db_path

_STATE = {
    "groups": [
        {
            "logic": "AND",
            "conditions": [{"field": "bot_family", "op": "eq", "value": "googlebot"}],
        }
    ],
    "sort": "hits:desc",
}


def _create_session(client: TestClient) -> str:
    res = client.post(
        "/api/v1/sessions",
        json={"label": "share", "site_url": "https://example.com"},
    )
    assert res.status_code == 201
    return str(res.json()["id"])


def test_create_and_resolve_shared_view(client: TestClient) -> None:
    sid = _create_session(client)
    res = client.post(f"/api/v1/sessions/{sid}/shared-views", json={"state": _STATE})
    assert res.status_code == 201
    body = res.json()
    # ID court : le point du chantier — l'URL tient largement sous 2000 chars.
    assert 8 <= len(body["id"]) <= 16
    assert body["expires_at"] is not None  # TTL 90 j par défaut

    got = client.get(f"/api/v1/sessions/{sid}/shared-views/{body['id']}")
    assert got.status_code == 200
    assert got.json()["state"] == _STATE


def test_shared_view_unknown_id_404(client: TestClient) -> None:
    sid = _create_session(client)
    res = client.get(f"/api/v1/sessions/{sid}/shared-views/doesnotexist")
    assert res.status_code == 404


def test_shared_view_scoped_to_session(client: TestClient) -> None:
    """Un lien créé sur la session A ne se résout pas via la session B."""
    sid_a = _create_session(client)
    sid_b = _create_session(client)
    share_id = client.post(f"/api/v1/sessions/{sid_a}/shared-views", json={"state": _STATE}).json()[
        "id"
    ]
    res = client.get(f"/api/v1/sessions/{sid_b}/shared-views/{share_id}")
    assert res.status_code == 404


def test_shared_view_expired_returns_410(client: TestClient) -> None:
    sid = _create_session(client)
    share_id = client.post(
        f"/api/v1/sessions/{sid}/shared-views",
        json={"state": _STATE, "ttl_days": 1},
    ).json()["id"]
    # Force l'expiration en base (pas de time-travel applicatif).
    conn = sqlite3.connect(str(metadata_db_path()))
    try:
        conn.execute(
            "UPDATE shared_views SET expires_at = '2020-01-01T00:00:00Z' WHERE id = ?",
            (share_id,),
        )
        conn.commit()
    finally:
        conn.close()
    res = client.get(f"/api/v1/sessions/{sid}/shared-views/{share_id}")
    assert res.status_code == 410


def test_shared_view_state_too_large_413(client: TestClient) -> None:
    sid = _create_session(client)
    huge = {"groups": [{"blob": "x" * 25_000}]}
    res = client.post(f"/api/v1/sessions/{sid}/shared-views", json={"state": huge})
    assert res.status_code == 413


def test_expired_links_purged_on_create(client: TestClient) -> None:
    """La création purge opportunément les liens expirés."""
    sid = _create_session(client)
    old_id = client.post(f"/api/v1/sessions/{sid}/shared-views", json={"state": _STATE}).json()[
        "id"
    ]
    conn = sqlite3.connect(str(metadata_db_path()))
    try:
        conn.execute(
            "UPDATE shared_views SET expires_at = '2020-01-01T00:00:00Z' WHERE id = ?",
            (old_id,),
        )
        conn.commit()
    finally:
        conn.close()
    client.post(f"/api/v1/sessions/{sid}/shared-views", json={"state": _STATE})
    conn = sqlite3.connect(str(metadata_db_path()))
    try:
        row = conn.execute("SELECT COUNT(*) FROM shared_views WHERE id = ?", (old_id,)).fetchone()
    finally:
        conn.close()
    assert row[0] == 0

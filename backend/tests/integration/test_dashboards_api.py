"""Integration tests for /api/v1/dashboards (Phase G)."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_full_dashboard_lifecycle(client: TestClient) -> None:
    # Create
    res = client.post(
        "/api/v1/dashboards",
        json={
            "name": "Audit avril",
            "layout": {"widgets": [{"id": "w1", "type": "kpi"}]},
            "session_id": "00000000-0000-0000-0000-000000000000",
        },
    )
    assert res.status_code == 201, res.text
    d = res.json()
    did = d["id"]
    assert d["name"] == "Audit avril"
    assert d["share_token"] is None

    # List
    listing = client.get("/api/v1/dashboards").json()
    assert any(x["id"] == did for x in listing["items"])

    # Get
    detail = client.get(f"/api/v1/dashboards/{did}").json()
    assert detail["layout"] == {"widgets": [{"id": "w1", "type": "kpi"}]}

    # Patch
    patched = client.patch(
        f"/api/v1/dashboards/{did}",
        json={"name": "Audit avril v2", "layout": {"widgets": []}},
    )
    assert patched.status_code == 200
    body = patched.json()
    assert body["name"] == "Audit avril v2"
    assert body["layout"] == {"widgets": []}

    # Delete
    deleted = client.delete(f"/api/v1/dashboards/{did}")
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/dashboards/{did}").status_code == 404


def test_share_token_and_public_access(client: TestClient) -> None:
    res = client.post("/api/v1/dashboards", json={"name": "Public", "layout": {"v": 1}})
    did = res.json()["id"]

    share = client.post(f"/api/v1/dashboards/{did}/share").json()
    assert share["share_token"]
    assert share["share_url"].startswith("/public/dashboards/")

    # Public access works
    pub = client.get(f"/api/v1/public/dashboards/{share['share_token']}")
    assert pub.status_code == 200
    body = pub.json()
    assert body["id"] == did
    assert body["name"] == "Public"
    # Pas de share_token dans la version publique
    assert "share_token" not in body

    # Token rotation invalide l'ancien
    second = client.post(f"/api/v1/dashboards/{did}/share").json()
    assert second["share_token"] != share["share_token"]
    assert client.get(f"/api/v1/public/dashboards/{share['share_token']}").status_code == 404
    assert client.get(f"/api/v1/public/dashboards/{second['share_token']}").status_code == 200

    # Revoke
    revoked = client.delete(f"/api/v1/dashboards/{did}/share").json()
    assert revoked["share_token"] is None
    assert client.get(f"/api/v1/public/dashboards/{second['share_token']}").status_code == 404


def test_invalid_token_returns_404(client: TestClient) -> None:
    assert client.get("/api/v1/public/dashboards/short").status_code == 404
    assert client.get("/api/v1/public/dashboards/x" * 50).status_code == 404


def test_patch_unknown_dashboard_returns_404(client: TestClient) -> None:
    res = client.patch(
        "/api/v1/dashboards/00000000-0000-0000-0000-000000000000",
        json={"name": "x"},
    )
    assert res.status_code == 404


def test_patch_rejects_unknown_fields(client: TestClient) -> None:
    res = client.post("/api/v1/dashboards", json={"name": "X"})
    did = res.json()["id"]
    bad = client.patch(
        f"/api/v1/dashboards/{did}",
        json={"share_token": "tampered"},
    )
    assert bad.status_code == 422

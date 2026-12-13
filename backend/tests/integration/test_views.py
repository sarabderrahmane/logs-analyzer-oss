"""T-B-38 — CRUD session_views."""

from __future__ import annotations

from fastapi.testclient import TestClient


def _create_session(client: TestClient) -> str:
    res = client.post(
        "/api/v1/sessions",
        json={"label": "L", "site_url": "https://example.com"},
    )
    return res.json()["id"]


def test_create_view_then_list(client: TestClient) -> None:
    sid = _create_session(client)
    create = client.post(
        f"/api/v1/sessions/{sid}/views",
        json={
            "name": "Top blog",
            "endpoint": "/sessions/{id}/top-urls",
            "params": {"section": "blog", "sort": "hits:desc"},
            "created_by": "alice@example.com",
        },
    )
    assert create.status_code == 201, create.text
    body = create.json()
    assert body["name"] == "Top blog"
    assert body["params"]["section"] == "blog"
    assert body["session_id"] == sid

    res = client.get(f"/api/v1/sessions/{sid}/views")
    assert res.status_code == 200
    items = res.json()
    assert len(items) == 1
    assert items[0]["id"] == body["id"]


def test_get_view_404_unknown_id(client: TestClient) -> None:
    sid = _create_session(client)
    res = client.get(f"/api/v1/sessions/{sid}/views/nope")
    assert res.status_code == 404


def test_patch_view_partial(client: TestClient) -> None:
    sid = _create_session(client)
    create = client.post(
        f"/api/v1/sessions/{sid}/views",
        json={
            "name": "v1",
            "endpoint": "/sessions/{id}/top-urls",
            "params": {"sort": "hits:desc"},
        },
    )
    vid = create.json()["id"]
    patch = client.patch(
        f"/api/v1/sessions/{sid}/views/{vid}",
        json={"name": "v2", "params": {"sort": "url_path:asc"}},
    )
    assert patch.status_code == 200
    body = patch.json()
    assert body["name"] == "v2"
    assert body["params"]["sort"] == "url_path:asc"
    # endpoint inchangé
    assert body["endpoint"] == "/sessions/{id}/top-urls"


def test_delete_view(client: TestClient) -> None:
    sid = _create_session(client)
    create = client.post(
        f"/api/v1/sessions/{sid}/views",
        json={"name": "x", "endpoint": "/foo", "params": {}},
    )
    vid = create.json()["id"]
    res = client.delete(f"/api/v1/sessions/{sid}/views/{vid}")
    assert res.status_code == 204
    res2 = client.get(f"/api/v1/sessions/{sid}/views/{vid}")
    assert res2.status_code == 404


def test_create_view_validates_name_required(client: TestClient) -> None:
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/views",
        json={"name": "", "endpoint": "/foo", "params": {}},
    )
    assert res.status_code == 422


def test_view_session_404_when_session_missing(client: TestClient) -> None:
    bogus = "00000000-0000-0000-0000-000000000000"
    res = client.post(
        f"/api/v1/sessions/{bogus}/views",
        json={"name": "x", "endpoint": "/foo", "params": {}},
    )
    assert res.status_code == 404


def test_views_isolated_per_session(client: TestClient) -> None:
    s1 = _create_session(client)
    s2 = _create_session(client)
    client.post(
        f"/api/v1/sessions/{s1}/views",
        json={"name": "a", "endpoint": "/foo", "params": {}},
    )
    items = client.get(f"/api/v1/sessions/{s2}/views").json()
    assert items == []

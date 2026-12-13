"""T-B-49 — multi-tenancy : projects + scoped sessions + api_keys."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_default_project_exists_after_init(client: TestClient) -> None:
    """La migration 0005 crée le projet "default" automatiquement."""
    res = client.get("/api/v1/projects/default")
    assert res.status_code == 200
    body = res.json()
    assert body["slug"] == "default"
    assert body["id"] == "00000000-0000-0000-0000-000000000002"


def test_create_project_and_get_by_slug(client: TestClient) -> None:
    res = client.post("/api/v1/projects", json={"name": "Acme SaaS"})
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["slug"] == "acme-saas"
    res2 = client.get(f"/api/v1/projects/{body['slug']}")
    assert res2.status_code == 200
    assert res2.json()["id"] == body["id"]


def test_create_project_collides_slug_then_uniques(client: TestClient) -> None:
    a = client.post("/api/v1/projects", json={"name": "Same Name"}).json()
    b = client.post("/api/v1/projects", json={"name": "Same Name"}).json()
    assert a["slug"] == "same-name"
    assert b["slug"] == "same-name-2"


def test_list_projects_includes_default(client: TestClient) -> None:
    client.post("/api/v1/projects", json={"name": "ZZ"})
    res = client.get("/api/v1/projects")
    assert res.status_code == 200
    body = res.json()
    assert body["total"] >= 2
    slugs = {p["slug"] for p in body["items"]}
    assert "default" in slugs


def test_patch_project(client: TestClient) -> None:
    p = client.post("/api/v1/projects", json={"name": "Initial"}).json()
    res = client.patch(
        f"/api/v1/projects/{p['slug']}",
        json={"name": "Renamed"},
    )
    assert res.status_code == 200
    assert res.json()["name"] == "Renamed"


def test_delete_project_default_refused(client: TestClient) -> None:
    res = client.delete("/api/v1/projects/default")
    assert res.status_code == 409


def test_delete_project_ok(client: TestClient) -> None:
    p = client.post("/api/v1/projects", json={"name": "Dispose"}).json()
    res = client.delete(f"/api/v1/projects/{p['slug']}")
    assert res.status_code == 200
    assert client.get(f"/api/v1/projects/{p['slug']}").status_code == 404


def test_create_session_in_project_then_list_isolation(client: TestClient) -> None:
    proj_a = client.post("/api/v1/projects", json={"name": "ProjA"}).json()
    proj_b = client.post("/api/v1/projects", json={"name": "ProjB"}).json()
    s_a = client.post(
        f"/api/v1/projects/{proj_a['slug']}/sessions",
        json={"label": "session-a", "site_url": "https://a.fr"},
    ).json()
    s_b = client.post(
        f"/api/v1/projects/{proj_b['slug']}/sessions",
        json={"label": "session-b", "site_url": "https://b.fr"},
    ).json()

    res_a = client.get(f"/api/v1/projects/{proj_a['slug']}/sessions").json()
    res_b = client.get(f"/api/v1/projects/{proj_b['slug']}/sessions").json()
    a_ids = {s["id"] for s in res_a["items"]}
    b_ids = {s["id"] for s in res_b["items"]}
    assert s_a["id"] in a_ids
    assert s_b["id"] not in a_ids
    assert s_b["id"] in b_ids
    assert s_a["id"] not in b_ids


def test_legacy_create_session_assigns_default_project(client: TestClient) -> None:
    """Les sessions créées via /api/v1/sessions atterrissent dans le projet default."""
    s = client.post(
        "/api/v1/sessions",
        json={"label": "legacy", "site_url": "https://legacy.fr"},
    ).json()
    res = client.get("/api/v1/projects/default/sessions").json()
    ids = {x["id"] for x in res["items"]}
    assert s["id"] in ids


def test_api_key_provisioning_and_listing(client: TestClient) -> None:
    p = client.post("/api/v1/projects", json={"name": "WithKey"}).json()
    created = client.post(
        f"/api/v1/projects/{p['slug']}/api-keys",
        json={"scopes": "session:read"},
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert "raw_key" in body and len(body["raw_key"]) > 16
    assert body["scopes"] == "session:read"
    listing = client.get(f"/api/v1/projects/{p['slug']}/api-keys").json()
    assert any(k["id"] == body["id"] for k in listing)
    # raw_key not in listing
    assert all("raw_key" not in k for k in listing)


def test_api_key_revoke(client: TestClient) -> None:
    p = client.post("/api/v1/projects", json={"name": "Rev"}).json()
    created = client.post(
        f"/api/v1/projects/{p['slug']}/api-keys",
        json={"scopes": ""},
    ).json()
    res = client.delete(f"/api/v1/api-keys/{created['id']}")
    assert res.status_code == 200
    listing = client.get(f"/api/v1/projects/{p['slug']}/api-keys").json()
    assert all(k["id"] != created["id"] for k in listing)


def test_get_unknown_project_404(client: TestClient) -> None:
    res = client.get("/api/v1/projects/nope-slug")
    assert res.status_code == 404


def test_create_project_invalid_slug_pattern_422(client: TestClient) -> None:
    res = client.post("/api/v1/projects", json={"name": "x", "slug": "Invalid Slug!"})
    assert res.status_code == 422

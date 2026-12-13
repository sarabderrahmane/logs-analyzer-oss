"""Phase 4.3 étape 1 — memberships par projet + isolation des JWT membres.

Sémantique :
- JWT admin : global (memberships ignorés).
- JWT non-admin avec ≥1 membership : ne voit que les sessions/projets de
  ses projets membres.
- JWT non-admin sans membership : comportement historique cross-tenant
  (compat MVP single-admin) — aucune installation existante ne change.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from logs_analyzer.config import get_settings
from logs_analyzer.services.auth_service import hash_password

_TEST_SECRET = "m" * 48
_ADMIN_EMAIL = "admin@example.com"
_ADMIN_PASSWORD = "correct horse battery staple"
_MEMBER_EMAIL = "seo@example.com"
_MEMBER_PASSWORD = "another horse battery staple"


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch, tmp_data_dir) -> Iterator[TestClient]:  # type: ignore[no-untyped-def]
    from logs_analyzer.main import create_app

    monkeypatch.setenv("JWT_SECRET", _TEST_SECRET)
    monkeypatch.setenv("ADMIN_EMAIL", _ADMIN_EMAIL)
    monkeypatch.setenv("ADMIN_PASSWORD_ARGON2", hash_password(_ADMIN_PASSWORD))
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    get_settings.cache_clear()
    app = create_app()
    with TestClient(app) as c:
        yield c
    get_settings.cache_clear()


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _seed_two_projects_with_sessions():  # type: ignore[no-untyped-def]
    from logs_analyzer import metadata
    from logs_analyzer.services import tenancy

    project_a = tenancy.create_project(name="Tenant A")
    project_b = tenancy.create_project(name="Tenant B")
    session_a = metadata.create_session(
        label="a", site_url="https://a.example", project_id=project_a.id
    )
    session_b = metadata.create_session(
        label="b", site_url="https://b.example", project_id=project_b.id
    )
    return project_a, project_b, session_a, session_b


def _create_member_user(client: TestClient, admin_headers: dict[str, str]) -> None:
    res = client.post(
        "/api/v1/auth/users",
        json={"email": _MEMBER_EMAIL, "password": _MEMBER_PASSWORD, "role": "viewer"},
        headers=admin_headers,
    )
    assert res.status_code in (200, 201), res.text


def test_member_sees_only_own_project_sessions(client: TestClient) -> None:
    project_a, _project_b, session_a, session_b = _seed_two_projects_with_sessions()
    admin = _login(client, _ADMIN_EMAIL, _ADMIN_PASSWORD)
    _create_member_user(client, admin)

    res = client.post(
        f"/api/v1/projects/{project_a.slug}/members",
        json={"email": _MEMBER_EMAIL, "role": "viewer"},
        headers=admin,
    )
    assert res.status_code == 201, res.text

    member = _login(client, _MEMBER_EMAIL, _MEMBER_PASSWORD)
    listing = client.get("/api/v1/sessions", headers=member)
    assert listing.status_code == 200
    ids = {item["id"] for item in listing.json()["items"]}
    assert session_a.id in ids
    assert session_b.id not in ids

    # Accès direct : la session hors membership est invisible (404).
    assert client.get(f"/api/v1/sessions/{session_a.id}", headers=member).status_code == 200
    assert client.get(f"/api/v1/sessions/{session_b.id}", headers=member).status_code == 404


def test_member_sees_only_own_projects(client: TestClient) -> None:
    project_a, project_b, _sa, _sb = _seed_two_projects_with_sessions()
    admin = _login(client, _ADMIN_EMAIL, _ADMIN_PASSWORD)
    _create_member_user(client, admin)
    client.post(
        f"/api/v1/projects/{project_a.slug}/members",
        json={"email": _MEMBER_EMAIL},
        headers=admin,
    )

    member = _login(client, _MEMBER_EMAIL, _MEMBER_PASSWORD)
    res = client.get("/api/v1/projects", headers=member)
    assert res.status_code == 200
    slugs = {item["slug"] for item in res.json()["items"]}
    assert project_a.slug in slugs
    assert project_b.slug not in slugs
    # Détail projet : un viewer JWT n'a pas le scope project:read
    # (comportement préexistant) → 403 quel que soit le membership.
    assert client.get(f"/api/v1/projects/{project_b.slug}", headers=member).status_code == 403


def test_user_without_membership_keeps_legacy_access(client: TestClient) -> None:
    """Compat MVP : un user sans membership garde l'accès cross-tenant."""
    _pa, _pb, session_a, session_b = _seed_two_projects_with_sessions()
    admin = _login(client, _ADMIN_EMAIL, _ADMIN_PASSWORD)
    _create_member_user(client, admin)

    member = _login(client, _MEMBER_EMAIL, _MEMBER_PASSWORD)
    listing = client.get("/api/v1/sessions", headers=member)
    ids = {item["id"] for item in listing.json()["items"]}
    assert session_a.id in ids
    assert session_b.id in ids


def test_admin_jwt_stays_global_despite_memberships(client: TestClient) -> None:
    project_a, _pb, session_a, session_b = _seed_two_projects_with_sessions()
    admin = _login(client, _ADMIN_EMAIL, _ADMIN_PASSWORD)
    # Même si quelqu'un ajoute l'admin comme membre d'un seul projet,
    # son rôle admin garde l'accès global.
    client.post(
        f"/api/v1/projects/{project_a.slug}/members",
        json={"email": _ADMIN_EMAIL},
        headers=admin,
    )
    listing = client.get("/api/v1/sessions", headers=admin)
    ids = {item["id"] for item in listing.json()["items"]}
    assert session_a.id in ids
    assert session_b.id in ids


def test_membership_crud_is_admin_only(client: TestClient) -> None:
    project_a, _pb, _sa, _sb = _seed_two_projects_with_sessions()
    admin = _login(client, _ADMIN_EMAIL, _ADMIN_PASSWORD)
    _create_member_user(client, admin)
    member = _login(client, _MEMBER_EMAIL, _MEMBER_PASSWORD)

    res = client.post(
        f"/api/v1/projects/{project_a.slug}/members",
        json={"email": "x@example.com"},
        headers=member,
    )
    assert res.status_code == 403
    assert (
        client.get(f"/api/v1/projects/{project_a.slug}/members", headers=member).status_code == 403
    )


def test_member_role_refines_under_global_cap(client: TestClient) -> None:
    """Phase 4.3 étape 2 — un editor GLOBAL déclaré viewer sur le projet A
    devient read-only sur les sessions de A, mais garde l'écriture sur B
    où il est editor. Le rôle par projet raffine, jamais n'upgrade."""
    project_a, project_b, session_a, session_b = _seed_two_projects_with_sessions()
    admin = _login(client, _ADMIN_EMAIL, _ADMIN_PASSWORD)
    res = client.post(
        "/api/v1/auth/users",
        json={"email": _MEMBER_EMAIL, "password": _MEMBER_PASSWORD, "role": "editor"},
        headers=admin,
    )
    assert res.status_code in (200, 201), res.text
    client.post(
        f"/api/v1/projects/{project_a.slug}/members",
        json={"email": _MEMBER_EMAIL, "role": "viewer"},
        headers=admin,
    )
    client.post(
        f"/api/v1/projects/{project_b.slug}/members",
        json={"email": _MEMBER_EMAIL, "role": "editor"},
        headers=admin,
    )

    member = _login(client, _MEMBER_EMAIL, _MEMBER_PASSWORD)
    # Lecture : OK sur les deux projets membres.
    assert client.get(f"/api/v1/sessions/{session_a.id}", headers=member).status_code == 200
    assert client.get(f"/api/v1/sessions/{session_b.id}", headers=member).status_code == 200
    # Écriture : viewer sur A → 403, editor sur B → 200.
    patched_a = client.patch(
        f"/api/v1/sessions/{session_a.id}", json={"label": "nope"}, headers=member
    )
    assert patched_a.status_code == 403, patched_a.text
    patched_b = client.patch(
        f"/api/v1/sessions/{session_b.id}", json={"label": "yep"}, headers=member
    )
    assert patched_b.status_code == 200, patched_b.text


def test_strict_mode_denies_users_without_membership(
    monkeypatch: pytest.MonkeyPatch, tmp_data_dir
) -> None:  # type: ignore[no-untyped-def]
    """Phase 4.3 étape 2 — TENANCY_STRICT=true : sans membership, un JWT
    non-admin ne voit AUCUNE session (deny-by-default). L'admin reste global."""
    from logs_analyzer.main import create_app

    monkeypatch.setenv("JWT_SECRET", _TEST_SECRET)
    monkeypatch.setenv("ADMIN_EMAIL", _ADMIN_EMAIL)
    monkeypatch.setenv("ADMIN_PASSWORD_ARGON2", hash_password(_ADMIN_PASSWORD))
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("TENANCY_STRICT", "true")
    get_settings.cache_clear()
    app = create_app()
    with TestClient(app) as strict_client:
        project_a, _pb, session_a, session_b = _seed_two_projects_with_sessions()
        admin = _login(strict_client, _ADMIN_EMAIL, _ADMIN_PASSWORD)
        _create_member_user(strict_client, admin)

        member = _login(strict_client, _MEMBER_EMAIL, _MEMBER_PASSWORD)
        listing = strict_client.get("/api/v1/sessions", headers=member)
        assert listing.status_code == 200
        assert listing.json()["items"] == []
        assert (
            strict_client.get(f"/api/v1/sessions/{session_a.id}", headers=member).status_code == 404
        )

        # Avec un membership, l'accès revient (limité au projet).
        strict_client.post(
            f"/api/v1/projects/{project_a.slug}/members",
            json={"email": _MEMBER_EMAIL},
            headers=admin,
        )
        member = _login(strict_client, _MEMBER_EMAIL, _MEMBER_PASSWORD)
        ids = {
            item["id"]
            for item in strict_client.get("/api/v1/sessions", headers=member).json()["items"]
        }
        assert ids == {session_a.id}
        assert session_b.id not in ids

        # L'admin reste global en mode strict.
        admin_ids = {
            item["id"]
            for item in strict_client.get("/api/v1/sessions", headers=admin).json()["items"]
        }
        assert {session_a.id, session_b.id} <= admin_ids
    get_settings.cache_clear()


def test_membership_upsert_list_delete(client: TestClient) -> None:
    project_a, _pb, _sa, _sb = _seed_two_projects_with_sessions()
    admin = _login(client, _ADMIN_EMAIL, _ADMIN_PASSWORD)

    created = client.post(
        f"/api/v1/projects/{project_a.slug}/members",
        json={"email": _MEMBER_EMAIL, "role": "viewer"},
        headers=admin,
    )
    assert created.status_code == 201
    # Upsert : re-POST avec un autre rôle met à jour sans dupliquer.
    updated = client.post(
        f"/api/v1/projects/{project_a.slug}/members",
        json={"email": _MEMBER_EMAIL, "role": "editor"},
        headers=admin,
    )
    assert updated.status_code == 201
    assert updated.json()["role"] == "editor"

    listing = client.get(f"/api/v1/projects/{project_a.slug}/members", headers=admin)
    assert listing.status_code == 200
    members = listing.json()
    assert len(members) == 1
    assert members[0]["user_email"] == _MEMBER_EMAIL

    deleted = client.delete(
        f"/api/v1/projects/{project_a.slug}/members/{_MEMBER_EMAIL}",
        headers=admin,
    )
    assert deleted.status_code == 200
    assert client.get(f"/api/v1/projects/{project_a.slug}/members", headers=admin).json() == []
    # Delete d'un membership absent → 404.
    assert (
        client.delete(
            f"/api/v1/projects/{project_a.slug}/members/{_MEMBER_EMAIL}",
            headers=admin,
        ).status_code
        == 404
    )

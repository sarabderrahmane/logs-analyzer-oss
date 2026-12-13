"""T-B-50 — Tests RBAC : ``Depends(require_role(...))`` sur les routes.

Couvre le mécanisme via la première route protégée : ``DELETE /sessions/{id}``
exige ``role=admin``. Pattern à reproduire sur d'autres routes au fil de
l'eau.

Matrice :

| Scénario                              | Attendu       |
|---------------------------------------|---------------|
| AUTH_REQUIRED=false, pas de creds     | 200 (bypass)  |
| AUTH_REQUIRED=true, viewer JWT        | 403           |
| AUTH_REQUIRED=true, editor JWT        | 403           |
| AUTH_REQUIRED=true, admin JWT         | 200           |
| AUTH_REQUIRED=true, X-API-Key statique| 200 (admin-eq)|
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from logs_analyzer.config import get_settings
from logs_analyzer.services.auth_service import (
    create_user,
    hash_password,
    issue_access_token,
)

_TEST_SECRET = "rbac-secret-fixture" * 3  # > 32 chars
_ADMIN_EMAIL = "admin-rbac@example.com"
_ADMIN_PASSWORD = "admin-rbac-password"


@pytest.fixture()
def rbac_client(monkeypatch: pytest.MonkeyPatch, tmp_data_dir: Path) -> Iterator[TestClient]:
    """TestClient avec AUTH_REQUIRED=true + env admin configuré."""
    from logs_analyzer.main import create_app

    monkeypatch.setenv("JWT_SECRET", _TEST_SECRET)
    monkeypatch.setenv("ADMIN_EMAIL", _ADMIN_EMAIL)
    monkeypatch.setenv("ADMIN_PASSWORD_ARGON2", hash_password(_ADMIN_PASSWORD))
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("API_KEYS", '["sk-rbac-static"]')
    get_settings.cache_clear()
    app = create_app()
    with TestClient(app) as c:
        yield c
    get_settings.cache_clear()


@pytest.fixture()
def dev_client(monkeypatch: pytest.MonkeyPatch, tmp_data_dir: Path) -> Iterator[TestClient]:
    """TestClient avec AUTH_REQUIRED=false — pour vérifier le bypass."""
    from logs_analyzer.main import create_app

    monkeypatch.setenv("JWT_SECRET", _TEST_SECRET)
    monkeypatch.setenv("ADMIN_EMAIL", _ADMIN_EMAIL)
    monkeypatch.setenv("ADMIN_PASSWORD_ARGON2", hash_password(_ADMIN_PASSWORD))
    get_settings.cache_clear()
    app = create_app()
    with TestClient(app) as c:
        yield c
    get_settings.cache_clear()


def _create_session(client: TestClient, headers: dict[str, str] | None = None) -> str:
    """Helper : crée une session metadata et retourne son ID."""
    res = client.post(
        "/api/v1/sessions",
        json={"label": "rbac-test", "site_url": "https://example.com"},
        headers=headers or {},
    )
    assert res.status_code in (200, 201), res.json()
    return res.json()["id"]


def test_delete_session_bypass_in_dev_mode(dev_client: TestClient) -> None:
    """``AUTH_REQUIRED=false`` : la dépendance ``require_role`` doit
    bypass et laisser DELETE passer sans aucun token."""
    sid = _create_session(dev_client)
    res = dev_client.delete(f"/api/v1/sessions/{sid}")
    assert res.status_code == 200, res.json()


def test_delete_session_admin_jwt_succeeds(rbac_client: TestClient) -> None:
    """JWT avec ``role=admin`` → DELETE accepté."""
    admin_token = issue_access_token(sub=_ADMIN_EMAIL, role="admin")
    h_admin = {"Authorization": f"Bearer {admin_token}"}
    sid = _create_session(rbac_client, h_admin)
    res = rbac_client.delete(f"/api/v1/sessions/{sid}", headers=h_admin)
    assert res.status_code == 200, res.json()


def _admin_creates_session(rbac_client: TestClient) -> str:
    """Bootstrap : admin crée une session, retourne son ID. Permet de
    tester DELETE avec un autre rôle sans dépendre du scope ``session:write``
    du rôle testé."""
    admin_token = issue_access_token(sub=_ADMIN_EMAIL, role="admin")
    return _create_session(rbac_client, {"Authorization": f"Bearer {admin_token}"})


def test_delete_session_viewer_jwt_returns_403(rbac_client: TestClient) -> None:
    """JWT avec ``role=viewer`` → DELETE refusé (403). La session est
    créée par admin pour isoler le test du RBAC sur DELETE."""
    sid = _admin_creates_session(rbac_client)

    create_user(email="viewer-rbac@example.com", password="viewerpass", role="viewer")
    login = rbac_client.post(
        "/api/v1/auth/login",
        json={"email": "viewer-rbac@example.com", "password": "viewerpass"},
    ).json()
    h_viewer = {"Authorization": f"Bearer {login['access_token']}"}

    res = rbac_client.delete(f"/api/v1/sessions/{sid}", headers=h_viewer)
    assert res.status_code == 403, res.json()


def test_delete_session_editor_jwt_returns_403(rbac_client: TestClient) -> None:
    """JWT avec ``role=editor`` → DELETE refusé. Confirme que la liste
    autorisée est strict (``admin`` seul) pour cette route critique."""
    sid = _admin_creates_session(rbac_client)

    create_user(email="editor-rbac@example.com", password="editorpass", role="editor")
    login = rbac_client.post(
        "/api/v1/auth/login",
        json={"email": "editor-rbac@example.com", "password": "editorpass"},
    ).json()
    h_editor = {"Authorization": f"Bearer {login['access_token']}"}

    res = rbac_client.delete(f"/api/v1/sessions/{sid}", headers=h_editor)
    assert res.status_code == 403


def test_delete_session_static_api_key_is_admin_equivalent(
    rbac_client: TestClient,
) -> None:
    """Une X-API-Key statique (configurée via ``API_KEYS``) a
    ``scopes={"*"}`` → traitée comme admin-equivalent."""
    h_key = {"X-API-Key": "sk-rbac-static"}
    sid = _create_session(rbac_client, h_key)
    res = rbac_client.delete(f"/api/v1/sessions/{sid}", headers=h_key)
    assert res.status_code == 200, res.json()


# ---------------------------------------------------------------------------
# Scope mapping par rôle (T-B-50 — editor != viewer au runtime)
# ---------------------------------------------------------------------------


def test_editor_can_create_session_viewer_cannot(rbac_client: TestClient) -> None:
    """``POST /sessions`` exige ``session:write``. Editor doit pouvoir le
    faire, viewer non — sinon le rôle ``editor`` est strictement équivalent
    à ``viewer`` et le distinguer n'a aucune valeur produit."""
    create_user(email="editor-write@example.com", password="editorpass", role="editor")
    create_user(email="viewer-write@example.com", password="viewerpass", role="viewer")

    editor_login = rbac_client.post(
        "/api/v1/auth/login",
        json={"email": "editor-write@example.com", "password": "editorpass"},
    ).json()
    viewer_login = rbac_client.post(
        "/api/v1/auth/login",
        json={"email": "viewer-write@example.com", "password": "viewerpass"},
    ).json()

    h_editor = {"Authorization": f"Bearer {editor_login['access_token']}"}
    h_viewer = {"Authorization": f"Bearer {viewer_login['access_token']}"}

    res_editor = rbac_client.post(
        "/api/v1/sessions",
        json={"label": "by-editor", "site_url": "https://example.com"},
        headers=h_editor,
    )
    assert res_editor.status_code in (200, 201), res_editor.json()

    res_viewer = rbac_client.post(
        "/api/v1/sessions",
        json={"label": "by-viewer", "site_url": "https://example.com"},
        headers=h_viewer,
    )
    assert res_viewer.status_code == 403, res_viewer.json()


# ---------------------------------------------------------------------------
# Matrice rôle × route — couvre le rollout T-B-50 (passe 2) sur les routers
# qui n'avaient aucun garde-fou (annotations, gsc, insights, views,
# schedules, export-schedules, log-manager, crawlobserver, sql-console).
#
# Stratégie : un seul write représentatif par router. Le ``Depends(require_role)``
# tourne en route-level dependency — il est évalué AVANT le handler, donc le
# 403 sort même si la ressource ciblée n'existe pas (pas besoin de fixturer
# une annotation/view/schedule réelle pour observer le refus côté viewer).
# ---------------------------------------------------------------------------


_FAKE_UUID = "00000000-0000-0000-0000-000000000001"


def _write_routes_for_matrix(session_id: str) -> list[tuple[str, str, dict]]:
    """Liste (method, url, json_body) — chaque tuple est une route d'écriture
    qui passe désormais par ``require_role("editor", "admin")``."""
    return [
        # annotations.py
        (
            "POST",
            f"/api/v1/sessions/{session_id}/annotations",
            {"kind": "note", "ts": "2026-05-01T00:00:00Z", "label": "x"},
        ),
        ("PATCH", f"/api/v1/sessions/{session_id}/annotations/{_FAKE_UUID}", {"label": "y"}),
        ("DELETE", f"/api/v1/sessions/{session_id}/annotations/{_FAKE_UUID}", {}),
        # views.py
        (
            "POST",
            f"/api/v1/sessions/{session_id}/views",
            {"name": "v", "endpoint": "/x", "params": {}},
        ),
        ("PATCH", f"/api/v1/sessions/{session_id}/views/{_FAKE_UUID}", {"name": "y"}),
        ("DELETE", f"/api/v1/sessions/{session_id}/views/{_FAKE_UUID}", {}),
        # schedules.py
        (
            "POST",
            f"/api/v1/sessions/{session_id}/schedules",
            {"cron": "*/5 * * * *", "source_kind": "manual"},
        ),
        ("PATCH", f"/api/v1/sessions/{session_id}/schedules/{_FAKE_UUID}", {"enabled": False}),
        ("DELETE", f"/api/v1/sessions/{session_id}/schedules/{_FAKE_UUID}", {}),
        # export_schedules.py
        (
            "POST",
            f"/api/v1/sessions/{session_id}/export-schedules",
            {"cron": "*/5 * * * *", "resource": "top-urls", "fmt": "csv"},
        ),
        (
            "PATCH",
            f"/api/v1/sessions/{session_id}/export-schedules/{_FAKE_UUID}",
            {"enabled": False},
        ),
        ("DELETE", f"/api/v1/sessions/{session_id}/export-schedules/{_FAKE_UUID}", {}),
        # log_manager.py
        (
            "POST",
            f"/api/v1/sessions/{session_id}/log-manager/reprocess?ingest_file_id={_FAKE_UUID}",
            {},
        ),
        # crawlobserver.py — POST /enrich-from-crawl (pas de body)
        ("POST", f"/api/v1/sessions/{session_id}/crawlobserver/enrich-from-crawl", {}),
        # gsc.py — POST /connect (body simple)
        (
            "POST",
            f"/api/v1/sessions/{session_id}/gsc/connect",
            {"property": "sc-domain:example.com"},
        ),
        # insights.py
        ("POST", f"/api/v1/sessions/{session_id}/insights:run", {}),
        (
            "PUT",
            f"/api/v1/sessions/{session_id}/insights/some-key/status",
            {"status": "acknowledged"},
        ),
        # sessions.py — writes ajoutés dans la même passe
        ("PATCH", f"/api/v1/sessions/{session_id}", {"label": "patched"}),
        ("POST", f"/api/v1/sessions/{session_id}/auto-crawl", {}),
        ("POST", f"/api/v1/sessions/{session_id}/enrich", {"pages": []}),
    ]


def _login(rbac_client: TestClient, email: str, password: str, role: str) -> dict[str, str]:
    create_user(email=email, password=password, role=role)
    res = rbac_client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.json()
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_viewer_blocked_on_all_writes(rbac_client: TestClient) -> None:
    """Pour chaque write des routers du rollout, viewer → 403.

    La session est créée par admin pour que ``validated_session_id`` ne
    rejette pas en 422/404 avant que la dépendance de rôle ne tourne.
    """
    sid = _admin_creates_session(rbac_client)
    h_viewer = _login(rbac_client, "viewer-matrix@example.com", "viewerpass", "viewer")

    for method, url, body in _write_routes_for_matrix(sid):
        res = rbac_client.request(method, url, json=body, headers=h_viewer)
        assert res.status_code == 403, f"{method} {url} expected 403, got {res.status_code}"


def test_editor_not_blocked_on_writes(rbac_client: TestClient) -> None:
    """Pour chaque write des routers, editor ne reçoit PAS 403. Les codes
    métier (404 ressource inexistante, 409 session pas processed, 422 body
    invalide selon l'ordre des dépendances, 200/201 succès) sont tous OK —
    on vérifie uniquement que le garde RBAC ne fait pas refuser editor.
    """
    sid = _admin_creates_session(rbac_client)
    h_editor = _login(rbac_client, "editor-matrix@example.com", "editorpass", "editor")

    for method, url, body in _write_routes_for_matrix(sid):
        res = rbac_client.request(method, url, json=body, headers=h_editor)
        assert res.status_code != 403, f"{method} {url} unexpectedly 403 for editor"


def test_admin_not_blocked_on_writes(rbac_client: TestClient) -> None:
    """Sanity : admin ne reçoit jamais 403 sur ces writes."""
    sid = _admin_creates_session(rbac_client)
    admin_token = issue_access_token(sub=_ADMIN_EMAIL, role="admin")
    h_admin = {"Authorization": f"Bearer {admin_token}"}

    for method, url, body in _write_routes_for_matrix(sid):
        res = rbac_client.request(method, url, json=body, headers=h_admin)
        assert res.status_code != 403, f"{method} {url} unexpectedly 403 for admin"


def test_jwt_principal_can_read_its_jobs(rbac_client: TestClient, logs_fixtures_dir: Path) -> None:
    """Bug attrapé par le smoke prod (audit P0.1) : les principals JWT sont
    cross-tenant (project_id=None) et ``_ensure_job_access`` exigeait un
    project_id → tout user UI recevait 404 en pollant SES PROPRES jobs dès
    que AUTH_REQUIRED=true. Ce test déroule upload → poll en JWT admin."""
    import io

    admin_token = issue_access_token(sub=_ADMIN_EMAIL, role="admin")
    headers = {"Authorization": f"Bearer {admin_token}"}
    sid = _create_session(rbac_client, headers)

    log_path = logs_fixtures_dir / "apache_combined_sample.log"
    res = rbac_client.post(
        f"/api/v1/sessions/{sid}/upload",
        files={"file": ("x.log", io.BytesIO(log_path.read_bytes()), "text/plain")},
        headers=headers,
    )
    assert res.status_code == 202, res.text
    job_id = res.json()["job_id"]

    poll = rbac_client.get(f"/api/v1/jobs/{job_id}", headers=headers)
    assert poll.status_code == 200, poll.text
    assert poll.json()["id"] == job_id

    # Un viewer JWT (scope session:read) lit aussi les jobs — l'UI de
    # progression n'est pas réservée à l'admin.
    from logs_analyzer.services.auth_service import create_user

    create_user(email="viewer-jobs@example.com", password="viewer-pw-1", role="viewer")
    login = rbac_client.post(
        "/api/v1/auth/login",
        json={"email": "viewer-jobs@example.com", "password": "viewer-pw-1"},
    ).json()
    h_viewer = {"Authorization": f"Bearer {login['access_token']}"}
    poll_viewer = rbac_client.get(f"/api/v1/jobs/{job_id}", headers=h_viewer)
    assert poll_viewer.status_code == 200, poll_viewer.text

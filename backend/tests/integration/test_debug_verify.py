"""T-B-55 — endpoint /api/v1/debug/verify."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


def test_verify_googlebot_ua(client: TestClient) -> None:
    res = client.get(
        "/api/v1/debug/verify",
        params={"ua": "Googlebot/2.1 (+http://www.google.com/bot.html)", "ip": "8.8.8.8"},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["family"] == "googlebot"
    # Sans IP range chargé en test, soit verified=False soit spoofed=True
    assert isinstance(body["verified"], bool)
    assert isinstance(body["spoofed"], bool)


def test_verify_human_ua(client: TestClient) -> None:
    res = client.get(
        "/api/v1/debug/verify",
        params={
            "ua": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0",
            "ip": "1.2.3.4",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["family"] == "human"
    assert body["verified"] is False
    assert body["spoofed"] is False


def test_verify_missing_params_422(client: TestClient) -> None:
    res = client.get("/api/v1/debug/verify")
    assert res.status_code == 422


# ---------------------------------------------------------------------------
# T-B-55 — admin-only RBAC sous AUTH_REQUIRED=true (T-B-50)
# ---------------------------------------------------------------------------


@pytest.fixture()
def auth_required_app(
    monkeypatch: pytest.MonkeyPatch,
    tmp_data_dir: Path,
) -> Iterator[TestClient]:
    """Client avec AUTH_REQUIRED=true pour activer ``require_role``."""
    from logs_analyzer.config import get_settings
    from logs_analyzer.services.auth_service import hash_password

    monkeypatch.setenv("JWT_SECRET", "test-secret-32chars-min-test-secret-32chars-min")
    monkeypatch.setenv("ADMIN_EMAIL", "admin-debug@example.com")
    monkeypatch.setenv("ADMIN_PASSWORD_ARGON2", hash_password("admin-debug-pw"))
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    get_settings.cache_clear()

    from logs_analyzer.main import create_app

    app = create_app()
    with TestClient(app) as c:
        yield c
    get_settings.cache_clear()


def test_verify_viewer_jwt_returns_403(auth_required_app: TestClient) -> None:
    """T-B-55 — viewer JWT ne peut PAS appeler /debug/verify."""
    from logs_analyzer.services.auth_service import create_user

    create_user(email="viewer-debug@example.com", password="viewerpass", role="viewer")
    login = auth_required_app.post(
        "/api/v1/auth/login",
        json={"email": "viewer-debug@example.com", "password": "viewerpass"},
    ).json()
    res = auth_required_app.get(
        "/api/v1/debug/verify",
        params={"ua": "Mozilla/5.0", "ip": "1.2.3.4"},
        headers={"Authorization": f"Bearer {login['access_token']}"},
    )
    assert res.status_code == 403, res.text


def test_verify_admin_jwt_succeeds(auth_required_app: TestClient) -> None:
    """T-B-55 — admin JWT passe."""
    from logs_analyzer.services.auth_service import issue_access_token

    token = issue_access_token(sub="admin-debug@example.com", role="admin")
    res = auth_required_app.get(
        "/api/v1/debug/verify",
        params={"ua": "Mozilla/5.0", "ip": "1.2.3.4"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200, res.text

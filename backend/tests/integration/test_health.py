"""T-B-12 — tests des healthchecks /health, /health/ready, /info."""

from __future__ import annotations


def test_health_returns_ok(client) -> None:  # type: ignore[no-untyped-def]
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "version" in body


def test_health_ready_returns_ready_in_clean_env(client) -> None:  # type: ignore[no-untyped-def]
    resp = client.get("/health/ready")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ready"
    assert body["checks"]["data_dir_writable"] is True
    assert body["checks"]["disk_free_bytes"] > 0
    assert "metadata_db_version" in body["checks"]


def test_info_exposes_features_and_limits(client) -> None:  # type: ignore[no-untyped-def]
    resp = client.get("/info")
    assert resp.status_code == 200
    body = resp.json()
    assert body["name"] == "logs-analyzer"
    assert "features" in body
    assert "auth_required" in body["features"]
    assert "rate_limit_enabled" in body["features"]
    assert "limits" in body
    assert body["limits"]["max_upload_bytes"] > 0


def test_health_endpoints_public_when_auth_required(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    """Avec auth_required=True, /health* et /info restent accessibles."""
    from fastapi.testclient import TestClient

    from logs_analyzer import config as config_mod
    from logs_analyzer.main import create_app

    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("API_KEYS", '["k1"]')
    config_mod.get_settings.cache_clear()

    with TestClient(create_app()) as c:
        for endpoint in ("/health", "/health/ready", "/info"):
            resp = c.get(endpoint)
            assert resp.status_code in (200, 503), endpoint

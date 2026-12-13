"""Phase 4.2 (audit P1) — attribution de l'acteur dans le journal d'audit.

Le middleware auth pose ``audit.current_actor`` pour la requête ;
les ``audit.record()`` des handlers héritent de l'identité authentifiée.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from logs_analyzer import audit


def _client_with_static_key(monkeypatch, tmp_data_dir):  # type: ignore[no-untyped-def]
    from logs_analyzer import config as config_mod
    from logs_analyzer.main import create_app

    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("API_KEYS", '["secret-key-1"]')
    config_mod.get_settings.cache_clear()
    return TestClient(create_app())


def test_mutation_with_static_api_key_attributed(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    with _client_with_static_key(monkeypatch, tmp_data_dir) as c:
        res = c.post(
            "/api/v1/sessions",
            json={"label": "audit-actor", "site_url": "https://example.com"},
            headers={"X-API-Key": "secret-key-1"},
        )
        assert res.status_code == 201

    rows = audit.query(action="session.create")
    assert rows, "audit row attendu pour session.create"
    assert rows[0]["actor"] == "api_key:static"


def test_mutation_in_dev_mode_stays_anonymous(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer import config as config_mod
    from logs_analyzer.main import create_app

    monkeypatch.setenv("AUTH_REQUIRED", "false")
    config_mod.get_settings.cache_clear()

    with TestClient(create_app()) as c:
        res = c.post(
            "/api/v1/sessions",
            json={"label": "dev-mode", "site_url": "https://example.com"},
        )
        assert res.status_code == 201

    rows = audit.query(action="session.create")
    assert rows
    assert rows[0]["actor"] == "anonymous"

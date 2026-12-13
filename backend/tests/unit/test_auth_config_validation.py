"""Audit P0.1 — fail-fast au boot si AUTH_REQUIRED=true sans credentials.

Avant : la stack bootait, ``/auth/login`` renvoyait 503 et toutes les
routes métier 401 — indiagnosticable depuis le frontend. Désormais
``create_app()`` refuse de démarrer avec un message actionnable.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from logs_analyzer import config as config_mod
from logs_analyzer.main import create_app

VALID_SECRET = "x" * 48


def _clear_settings_cache() -> None:
    config_mod.get_settings.cache_clear()


def test_auth_required_without_credentials_refuses_to_boot(
    tmp_data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.delenv("JWT_SECRET", raising=False)
    monkeypatch.delenv("ADMIN_EMAIL", raising=False)
    monkeypatch.delenv("ADMIN_PASSWORD_ARGON2", raising=False)
    monkeypatch.delenv("API_KEYS", raising=False)
    _clear_settings_cache()
    try:
        with pytest.raises(RuntimeError, match="AUTH_REQUIRED"):
            create_app()
    finally:
        _clear_settings_cache()


def test_auth_required_with_jwt_admin_boots(
    tmp_data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("JWT_SECRET", VALID_SECRET)
    monkeypatch.setenv("ADMIN_EMAIL", "admin@example.com")
    monkeypatch.setenv("ADMIN_PASSWORD_ARGON2", "$argon2id$fake-hash-for-boot")
    _clear_settings_cache()
    try:
        app = create_app()
        assert app is not None
    finally:
        _clear_settings_cache()


def test_auth_required_with_api_keys_only_boots(
    tmp_data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """API keys seules = déploiement headless légal (warning, pas d'échec)."""
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.delenv("JWT_SECRET", raising=False)
    monkeypatch.delenv("ADMIN_EMAIL", raising=False)
    monkeypatch.delenv("ADMIN_PASSWORD_ARGON2", raising=False)
    monkeypatch.setenv("API_KEYS", '["k-static-1"]')
    _clear_settings_cache()
    try:
        app = create_app()
        assert app is not None
    finally:
        _clear_settings_cache()


def test_auth_disabled_boots_without_any_credential(tmp_data_dir: Path) -> None:
    """Dev par défaut : AUTH_REQUIRED=false → aucun credential exigé."""
    app = create_app()
    assert app is not None

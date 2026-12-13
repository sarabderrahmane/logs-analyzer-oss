"""T-B-50 — Tests de la Celery task ``logs_analyzer.auth.purge_refresh_tokens``."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from logs_analyzer.config import get_settings
from logs_analyzer.services.auth_service import (
    _record_active_refresh_jti,
    hash_password,
    issue_refresh_token,
)


@pytest.fixture()
def auth_env(monkeypatch: pytest.MonkeyPatch) -> str:
    plain = "test-pwd"
    hashed = hash_password(plain)
    monkeypatch.setenv("JWT_SECRET", "z" * 48)
    monkeypatch.setenv("ADMIN_EMAIL", "admin@x.com")
    monkeypatch.setenv("ADMIN_PASSWORD_ARGON2", hashed)
    get_settings.cache_clear()
    yield plain
    get_settings.cache_clear()


def test_purge_task_removes_only_expired(auth_env: str, tmp_data_dir: Path) -> None:
    """La task Celery purge bien les expirés et laisse les actifs."""
    from logs_analyzer.tasks.auth_task import purge_refresh_tokens

    now = datetime.now(UTC)
    _record_active_refresh_jti(
        jti="expired-1",
        subject="admin@x.com",
        issued_at=now - timedelta(days=10),
        expires_at=now - timedelta(days=2),
    )
    _record_active_refresh_jti(
        jti="expired-2",
        subject="admin@x.com",
        issued_at=now - timedelta(days=8),
        expires_at=now - timedelta(hours=1),
    )
    # Un actif via issue_refresh_token (exp = now + 7j par défaut).
    active = issue_refresh_token(sub="admin@x.com", role="admin")
    assert active

    result = purge_refresh_tokens.run()
    assert result == {"removed": 2}


def test_purge_task_idempotent(auth_env: str, tmp_data_dir: Path) -> None:
    """Une 2e exécution immédiate ne supprime plus rien — la task est
    idempotente, OK à re-runner même sans nouveaux expirés."""
    from logs_analyzer.tasks.auth_task import purge_refresh_tokens

    issue_refresh_token(sub="admin@x.com", role="admin")
    first = purge_refresh_tokens.run()
    assert first == {"removed": 0}
    second = purge_refresh_tokens.run()
    assert second == {"removed": 0}


def test_purge_task_on_empty_table(auth_env: str, tmp_data_dir: Path) -> None:
    """Pas de refresh émis du tout : la task ne plante pas, retourne 0."""
    from logs_analyzer.tasks.auth_task import purge_refresh_tokens

    result = purge_refresh_tokens.run()
    assert result == {"removed": 0}

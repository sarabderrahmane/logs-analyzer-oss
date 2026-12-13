"""Phase 4.6 — bootstrap OpenTelemetry (gating, no-op gracieux)."""

from __future__ import annotations

import pytest

from logs_analyzer.config import get_settings
from logs_analyzer.observability import otel


def _otel_libs_present() -> bool:
    try:
        import opentelemetry.instrumentation.fastapi  # noqa: F401

        return True
    except ImportError:
        return False


def test_setup_tracing_noop_when_disabled(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "otel_enabled", False)
    monkeypatch.setattr(otel, "_TRACING_STARTED", False)
    # Objet quelconque : désactivé, la fonction sort avant de toucher l'app.
    assert otel.setup_tracing(object()) is False


def test_instrument_celery_noop_when_disabled(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "otel_enabled", False)
    monkeypatch.setattr(otel, "_CELERY_INSTRUMENTED", False)
    assert otel.instrument_celery() is False


def test_setup_tracing_graceful_when_libs_missing(monkeypatch) -> None:
    if _otel_libs_present():
        pytest.skip("libs OTel installées : chemin no-op non exercé")
    monkeypatch.setattr(get_settings(), "otel_enabled", True)
    monkeypatch.setattr(otel, "_TRACING_STARTED", False)
    # Activé mais libs absentes → warning + no-op, jamais d'exception.
    assert otel.setup_tracing(object()) is False


def test_instrument_celery_graceful_when_libs_missing(monkeypatch) -> None:
    if _otel_libs_present():
        pytest.skip("libs OTel installées : chemin no-op non exercé")
    monkeypatch.setattr(get_settings(), "otel_enabled", True)
    monkeypatch.setattr(otel, "_CELERY_INSTRUMENTED", False)
    assert otel.instrument_celery() is False


def test_create_app_builds_with_otel_default() -> None:
    """create_app() reste sain avec OTel off par défaut (smoke)."""
    from logs_analyzer.main import create_app

    app = create_app()
    assert app is not None

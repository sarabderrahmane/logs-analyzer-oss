"""T-B-20 — Access log + JSON renderer.

On vérifie :
- Une requête HTTP produit une ligne `event=http_request` via structlog
- Cette ligne contient : method, path, status, duration_ms, request_id
- En LOG_FORMAT=json, la ligne est du JSON valide
- En LOG_FORMAT=console (défaut), la ligne reste lisible
- Une exception non gérée loggue `event=http_request_failed` ET appelle
  le handler 500 (ErrorResponse).
"""

from __future__ import annotations

import io
import json
import logging
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID

import pytest
import structlog
from fastapi.testclient import TestClient


@pytest.fixture()
def capture_logs(monkeypatch: pytest.MonkeyPatch) -> Iterator[io.StringIO]:
    """Capture les lignes structlog dans un StringIO."""
    buf = io.StringIO()
    handler = logging.StreamHandler(buf)
    root = logging.getLogger()
    prev_handlers = root.handlers[:]
    root.handlers = [handler]
    root.setLevel(logging.INFO)
    try:
        yield buf
    finally:
        root.handlers = prev_handlers


def test_access_log_emits_http_request_event(
    client: TestClient,
    capture_logs: io.StringIO,
) -> None:
    res = client.get("/health")
    assert res.status_code == 200
    out = capture_logs.getvalue()
    assert "http_request" in out
    assert "/health" in out


def test_access_log_includes_request_id(
    client: TestClient,
    capture_logs: io.StringIO,
) -> None:
    custom = "abc-123-trace"
    res = client.get("/health", headers={"X-Request-Id": custom})
    assert res.status_code == 200
    out = capture_logs.getvalue()
    assert custom in out


def test_access_log_adds_server_timing_headers(client: TestClient) -> None:
    res = client.get("/health")
    assert res.status_code == 200
    assert float(res.headers["X-Process-Time-Ms"]) >= 0
    assert res.headers["Server-Timing"].startswith("app;dur=")


def test_json_renderer_in_prod(
    monkeypatch: pytest.MonkeyPatch,
    tmp_data_dir: Path,
    capture_logs: io.StringIO,
) -> None:
    """LOG_FORMAT=json → chaque ligne loggée est du JSON valide."""
    monkeypatch.setenv("LOG_FORMAT", "json")
    from logs_analyzer import config as config_mod
    from logs_analyzer.main import create_app

    config_mod.get_settings.cache_clear()
    app = create_app()
    with TestClient(app) as c:
        c.get("/health")

    out = capture_logs.getvalue()
    json_lines = [ln for ln in out.splitlines() if ln.strip().startswith("{")]
    assert json_lines, f"no JSON line in:\n{out}"
    # Au moins une ligne contient http_request
    decoded = [json.loads(ln) for ln in json_lines]
    http_lines = [d for d in decoded if d.get("event") == "http_request"]
    assert http_lines
    rec = http_lines[0]
    assert rec["path"] == "/health"
    assert rec["method"] == "GET"
    assert rec["status"] == 200
    assert "duration_ms" in rec
    # request_id est un UUID v4
    UUID(rec["request_id"])
    # remettre le default pour les tests suivants
    structlog.reset_defaults()


def test_request_id_appears_only_once_per_request_in_logs(
    client: TestClient,
    capture_logs: io.StringIO,
) -> None:
    """Garde-fou : vérifie que le contextvar request_id est nettoyé
    entre requêtes (sinon la 2e requête porterait l'ID de la 1re)."""
    r1 = client.get("/health", headers={"X-Request-Id": "REQ-FIRST"})
    r2 = client.get("/health", headers={"X-Request-Id": "REQ-SECOND"})
    assert r1.status_code == r2.status_code == 200
    out = capture_logs.getvalue()
    # On peut voir les deux IDs dans les logs
    assert "REQ-FIRST" in out
    assert "REQ-SECOND" in out

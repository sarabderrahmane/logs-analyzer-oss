"""Vérification du déclenchement automatique d'un crawl CrawlObserver.

Comportement attendu (Phase 1) : ajouter une session avec un ``site_url``
puis uploader un premier fichier de logs doit déclencher automatiquement
un crawl CrawlObserver sur l'URL d'accueil, persister le
``crawlobserver_session_id`` retourné et marquer la session
``crawlobserver_status='triggered'``.

On stub ``CrawlObserverClient`` en mémoire pour ne pas dépendre d'une
instance CrawlObserver réelle : ce qui est validé ici, c'est la logique
de déclenchement + persistance + le câblage upload→trigger.
"""

from __future__ import annotations

import io
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from logs_analyzer import metadata
from logs_analyzer.services import auto_crawl
from logs_analyzer.services.crawlobserver_client import (
    CrawlObserverClient,
    CrawlObserverClientError,
    CrawlObserverNotConfiguredError,
)

# ---------------------------------------------------------------------------
# Stubs CrawlObserverClient
# ---------------------------------------------------------------------------


class _OkStub(CrawlObserverClient):
    """Répond à /crawl comme une instance CrawlObserver saine."""

    captured_payload: dict | None = None

    def __init__(self, **_kw):  # ne touche pas au réseau / config
        pass

    async def start_crawl(self, payload):
        type(self).captured_payload = payload
        return {"session_id": "co-remote-42", "status": "started"}


class _ErrorStub(CrawlObserverClient):
    def __init__(self, **_kw):
        pass

    async def start_crawl(self, payload):
        raise CrawlObserverClientError("boom", status_code=502)


class _NoIdStub(CrawlObserverClient):
    def __init__(self, **_kw):
        pass

    async def start_crawl(self, payload):
        return {"status": "started"}  # pas de session_id


# ---------------------------------------------------------------------------
# 1) Service trigger_for_session — logique de production isolée
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_trigger_persists_remote_id_and_status(tmp_data_dir, monkeypatch) -> None:
    monkeypatch.setattr(auto_crawl, "CrawlObserverClient", _OkStub)
    _OkStub.captured_payload = None
    s = metadata.create_session(label="L", site_url="https://acme.example")

    data = await auto_crawl.trigger_for_session(s.id)

    assert data == {"session_id": "co-remote-42", "status": "started"}
    refreshed = metadata.get_session(s.id)
    assert refreshed.crawlobserver_session_id == "co-remote-42"
    assert refreshed.crawlobserver_status == "triggered"
    # Le payload part bien avec l'URL d'accueil comme seed.
    assert _OkStub.captured_payload["seeds"] == ["https://acme.example"]
    assert _OkStub.captured_payload["fetch_sitemaps"] is True
    # Le crawl s'identifie comme Googlebot : indispensable pour que les
    # sites full-JS avec prerender robots servent le HTML rendu (sinon
    # aucun lien vu → maillage faux).
    assert "Googlebot" in _OkStub.captured_payload["user_agent"]


def test_build_crawl_payload_uses_googlebot_user_agent(tmp_data_dir) -> None:
    """L'UA par défaut du crawl de référence est Googlebot Smartphone."""
    payload = auto_crawl.build_crawl_payload("https://acme.example")
    assert "Googlebot/2.1" in payload["user_agent"]
    assert payload["user_agent"].startswith("Mozilla/5.0 (Linux; Android")


@pytest.mark.asyncio
async def test_trigger_marks_failed_on_client_error(tmp_data_dir, monkeypatch) -> None:
    monkeypatch.setattr(auto_crawl, "CrawlObserverClient", _ErrorStub)
    s = metadata.create_session(label="L", site_url="https://acme.example")

    data = await auto_crawl.trigger_for_session(s.id)

    assert data is None
    assert metadata.get_session(s.id).crawlobserver_status == "failed"


@pytest.mark.asyncio
async def test_trigger_marks_failed_when_no_id_returned(tmp_data_dir, monkeypatch) -> None:
    monkeypatch.setattr(auto_crawl, "CrawlObserverClient", _NoIdStub)
    s = metadata.create_session(label="L", site_url="https://acme.example")

    data = await auto_crawl.trigger_for_session(s.id)

    assert data is None
    assert metadata.get_session(s.id).crawlobserver_status == "failed"


@pytest.mark.asyncio
async def test_trigger_marks_not_configured(tmp_data_dir, monkeypatch) -> None:
    def _boom(**_kw):
        raise CrawlObserverNotConfiguredError("no base url")

    monkeypatch.setattr(auto_crawl, "CrawlObserverClient", _boom)
    s = metadata.create_session(label="L", site_url="https://acme.example")

    data = await auto_crawl.trigger_for_session(s.id)

    assert data is None
    assert metadata.get_session(s.id).crawlobserver_status == "not_configured"


@pytest.mark.asyncio
async def test_trigger_skips_without_site_url(tmp_data_dir, monkeypatch) -> None:
    called = False

    class _NeverStub(CrawlObserverClient):
        def __init__(self, **_kw):
            nonlocal called
            called = True

    monkeypatch.setattr(auto_crawl, "CrawlObserverClient", _NeverStub)
    s = metadata.create_session(label="L", site_url="")

    data = await auto_crawl.trigger_for_session(s.id)

    assert data is None
    assert called is False


# ---------------------------------------------------------------------------
# 2) Câblage bout-en-bout : upload d'un log déclenche l'auto-crawl
# ---------------------------------------------------------------------------


def test_upload_triggers_auto_crawl(
    client: TestClient, logs_fixtures_dir: Path, monkeypatch
) -> None:
    """Le 1er upload d'une session avec site_url déclenche le crawl auto."""
    import logs_analyzer.services.auto_crawl as ac

    monkeypatch.setattr(ac, "CrawlObserverClient", _OkStub)

    res = client.post(
        "/api/v1/sessions",
        json={"label": "auto", "site_url": "https://acme.example"},
    )
    assert res.status_code == 201, res.text
    sid = res.json()["id"]

    log_content = (logs_fixtures_dir / "apache_combined_sample.log").read_bytes()
    up = client.post(
        f"/api/v1/sessions/{sid}/upload",
        files={"file": ("x.log", io.BytesIO(log_content), "text/plain")},
    )
    assert up.status_code == 202, up.text

    # Le trigger est fire-and-forget sur l'event loop du portal anyio ;
    # on laisse quelques cycles au loop pour l'exécuter.
    deadline = time.monotonic() + 10.0
    status = None
    while time.monotonic() < deadline:
        refreshed = metadata.get_session(sid)
        status = refreshed.crawlobserver_status if refreshed else None
        if status == "triggered":
            break
        time.sleep(0.1)

    assert status == "triggered", f"auto-crawl non déclenché (status={status})"
    assert metadata.get_session(sid).crawlobserver_session_id == "co-remote-42"

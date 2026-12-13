"""Integration tests pour /api/v1/crawlobserver/remote/* (Phase C).

On patch ``CrawlObserverClient`` en mémoire pour ne pas dépendre d'une
instance CrawlObserver réelle.
"""

from __future__ import annotations

import gzip
import io
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from logs_analyzer.services.crawlobserver_client import (
    CrawlObserverClient,
    RemoteSession,
)


def _make_export_bytes() -> bytes:
    records = [
        {
            "t": "meta",
            "v": 1,
            "session": {
                "id": "remote-1",
                "started_at": "2026-04-10T13:00:00Z",
                "finished_at": "2026-04-10T14:00:00Z",
                "status": "completed",
                "seed_urls": [],
                "config": "",
                "pages_crawled": 1,
                "user_agent": "x",
            },
        },
        {
            "t": "page",
            "d": {
                "url": "https://example.com/produits/chaussures-running",
                "status_code": 200,
                "is_indexable": True,
                "canonical_is_self": True,
                "depth": 1,
                "pagerank": 0.8,
            },
        },
    ]
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb") as g:
        for r in records:
            g.write(json.dumps(r).encode("utf-8") + b"\n")
    return buf.getvalue()


def _create_processed_session(client: TestClient, logs_dir: Path) -> str:
    res = client.post(
        "/api/v1/sessions",
        json={"label": "L", "site_url": "https://example.com"},
    )
    sid = res.json()["id"]
    log_content = (logs_dir / "apache_combined_sample.log").read_bytes()
    upload = client.post(
        f"/api/v1/sessions/{sid}/upload",
        files={"file": ("x.log", io.BytesIO(log_content), "text/plain")},
    )
    assert upload.status_code == 202
    return sid


@pytest.fixture()
def patched_client(monkeypatch):
    """Force CrawlObserverClient à utiliser un base_url stub et patch les méthodes."""
    monkeypatch.setenv("CRAWLOBSERVER_BASE_URL", "http://co.test/api")

    class _Stub(CrawlObserverClient):
        def __init__(self, **kw):
            kw.setdefault("base_url", "http://co.test/api")
            super().__init__(**kw)

        async def health(self):
            return {"status": "ok"}

        async def list_sessions(self, **kwargs):
            return [
                RemoteSession(
                    id="remote-1",
                    status="completed",
                    pages_crawled=42,
                    seed_urls=["https://example.com"],
                ),
                RemoteSession(
                    id="remote-2",
                    status="running",
                    pages_crawled=10,
                    is_running=True,
                ),
            ], 2

        async def start_crawl(self, payload):
            return {"session_id": "new-session", "status": "started"}

        async def download_export(self, session_id, target_path, **kw):
            data = _make_export_bytes()
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_bytes(data)
            return len(data)

    monkeypatch.setattr("logs_analyzer.api.crawlobserver.CrawlObserverClient", _Stub)
    yield


def test_remote_health_returns_reachable(client: TestClient, patched_client) -> None:
    res = client.get("/api/v1/crawlobserver/remote/health")
    assert res.status_code == 200
    body = res.json()
    assert body["reachable"] is True
    assert body["base_url"]


def test_remote_sessions_returns_paginated(client: TestClient, patched_client) -> None:
    res = client.get("/api/v1/crawlobserver/remote/sessions")
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 2
    assert len(body["items"]) == 2
    assert body["items"][0]["id"] == "remote-1"
    assert body["items"][1]["is_running"] is True


def test_remote_crawl_dispatches(client: TestClient, patched_client) -> None:
    res = client.post(
        "/api/v1/crawlobserver/remote/crawl",
        json={"seeds": ["https://example.com"], "max_pages": 100},
    )
    assert res.status_code == 201, res.text
    assert res.json() == {"session_id": "new-session", "status": "started"}


def test_remote_crawl_validates_seeds(client: TestClient, patched_client) -> None:
    res = client.post(
        "/api/v1/crawlobserver/remote/crawl",
        json={"seeds": []},
    )
    # Pydantic 422 si vide ? Non, le schéma autorise une liste vide ; le client
    # backend renverra 502 (CrawlObserverClientError). On vérifie juste l'erreur.
    assert res.status_code in (400, 422, 502)


def test_import_from_remote_downloads_and_imports(
    client: TestClient, patched_client, logs_fixtures_dir: Path
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.post(
        f"/api/v1/sessions/{sid}/crawlobserver/import-from-remote",
        json={
            "remote_session_id": "remote-1",
            "label": "from-remote",
            "replace_existing": True,
            "enrich_logs": True,
        },
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["pages"] == 1
    assert body["external_session_id"] == "remote-1"

    # Vérifie qu'un import a bien été enregistré
    listing = client.get(f"/api/v1/sessions/{sid}/crawlobserver/imports").json()
    assert len(listing) == 1
    assert listing[0]["label"] == "from-remote"
    assert listing[0]["external_session_id"] == "remote-1"


def test_remote_health_no_config_returns_unreachable(client: TestClient, monkeypatch) -> None:
    """Sans CRAWLOBSERVER_BASE_URL ni fichier de découverte, health=false."""
    monkeypatch.setenv("CRAWLOBSERVER_BASE_URL", "")
    # Forcer la non-découverte en redirigeant HOME vers un répertoire vierge.
    import tempfile

    with tempfile.TemporaryDirectory() as fake_home:
        monkeypatch.setenv("USERPROFILE", fake_home)  # Windows
        monkeypatch.setenv("HOME", fake_home)
        # Vide le cache settings
        from logs_analyzer.config import get_settings

        get_settings.cache_clear()
        res = client.get("/api/v1/crawlobserver/remote/health")
        assert res.status_code == 200
        body = res.json()
        assert body["reachable"] is False
        assert body["detail"]

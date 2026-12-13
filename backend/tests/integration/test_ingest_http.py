"""T-B-57 phase 3 — Ingestion HTTP / Cloudflare Logpush.

Le connecteur pull un manifest (``{"files": [{url, name}, ...]}``)
puis télécharge les nouveaux fichiers. Tests via ``pytest-httpx``.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from pytest_httpx import HTTPXMock

from logs_analyzer import metadata
from logs_analyzer.services import source_registry
from logs_analyzer.services.secret_box import generate_key


@pytest.fixture
def _encryption_key(monkeypatch: pytest.MonkeyPatch, tmp_data_dir: Path) -> str:
    from logs_analyzer import config as config_mod

    key = generate_key()
    monkeypatch.setenv("LOG_SOURCES_ENCRYPTION_KEY", key)
    config_mod.get_settings.cache_clear()
    return key


@pytest.fixture
def _disable_pytest_httpx_assert(monkeypatch: pytest.MonkeyPatch) -> None:
    """pytest-httpx exige par défaut qu'on consomme toutes les requêtes
    enregistrées et lève sinon. Le test du delta ne consomme que le
    manifest au 2nd tick (puisqu'aucun fichier n'est nouveau), donc on
    désactive l'assert pour les tests concernés via le fixture
    ``non_mocked_hosts`` qui sera utilisé par ceux-ci."""
    _ = monkeypatch  # placeholder ; les tests passent un fixture httpx_mock dédié


def _payload(logs_fixtures_dir: Path) -> bytes:
    return (logs_fixtures_dir / "apache_combined_sample.log").read_bytes()


MANIFEST_URL = "https://logs.example.com/manifest.json"


def test_http_pulls_three_files_from_manifest(
    tmp_data_dir: Path,
    _encryption_key: str,
    logs_fixtures_dir: Path,
    httpx_mock: HTTPXMock,
) -> None:
    """Pattern Cloudflare Logpush : manifest JSON → 3 fichiers."""
    payload = _payload(logs_fixtures_dir)
    httpx_mock.add_response(
        url=MANIFEST_URL,
        json={
            "files": [
                {"url": "https://logs.example.com/2026-05-20.log", "name": "2026-05-20.log"},
                {"url": "https://logs.example.com/2026-05-21.log", "name": "2026-05-21.log"},
                {"url": "https://logs.example.com/2026-05-22.log", "name": "2026-05-22.log"},
            ]
        },
    )
    for date in ("2026-05-20", "2026-05-21", "2026-05-22"):
        httpx_mock.add_response(
            url=f"https://logs.example.com/{date}.log",
            content=payload,
        )

    sess = metadata.create_session(label="http-test", site_url="https://example.com")
    source = source_registry.create_source(
        project_id="proj-test",
        kind="http",
        name="cf logpush",
        config={"manifest_url": MANIFEST_URL, "suffix": ".log"},
        default_session_id=sess.id,
    )

    from logs_analyzer.tasks.ingest_remote_task import ingest_remote_task

    result = ingest_remote_task(source.id)
    assert result["status"] == "done"
    assert result["files_pulled"] == 3
    assert result["new_cursor"] == "2026-05-22.log"

    from logs_analyzer.storage import session_db_connection

    with session_db_connection(sess.id, read_only=True) as conn:
        count = conn.execute("SELECT COUNT(*) FROM log_hits").fetchone()[0]
    assert count > 0


def test_http_sends_bearer_and_extra_headers(
    tmp_data_dir: Path,
    _encryption_key: str,
    logs_fixtures_dir: Path,
    httpx_mock: HTTPXMock,
) -> None:
    """Vérifie que le bearer token + headers custom sont propagés sur
    *toutes* les requêtes (manifest + download)."""
    payload = _payload(logs_fixtures_dir)
    httpx_mock.add_response(
        url=MANIFEST_URL,
        json=[{"url": "https://logs.example.com/a.log", "name": "a.log"}],
        match_headers={"Authorization": "Bearer s3cret", "CF-Access-Client-Id": "abc.access"},
    )
    httpx_mock.add_response(
        url="https://logs.example.com/a.log",
        content=payload,
        match_headers={"Authorization": "Bearer s3cret", "CF-Access-Client-Id": "abc.access"},
    )

    sess = metadata.create_session(label="http-auth", site_url="https://example.com")
    source = source_registry.create_source(
        project_id="proj-test",
        kind="cloudflare_logpush",
        name="cf",
        config={
            "manifest_url": MANIFEST_URL,
            "bearer_token": "s3cret",
            "headers": {"CF-Access-Client-Id": "abc.access"},
        },
        default_session_id=sess.id,
    )

    from logs_analyzer.tasks.ingest_remote_task import ingest_remote_task

    result = ingest_remote_task(source.id)
    assert result["status"] == "done"
    assert result["files_pulled"] == 1


def test_http_delta_skips_files_at_or_below_cursor(
    tmp_data_dir: Path,
    _encryption_key: str,
    logs_fixtures_dir: Path,
    httpx_mock: HTTPXMock,
) -> None:
    """Le 2ème tick reçoit le même manifest mais ne ré-télécharge pas
    les fichiers ≤ cursor."""
    payload = _payload(logs_fixtures_dir)
    manifest = {
        "files": [
            {"url": "https://logs.example.com/a.log", "name": "a.log"},
            {"url": "https://logs.example.com/b.log", "name": "b.log"},
        ]
    }
    # Tick 1 : manifest + 2 fichiers.
    httpx_mock.add_response(url=MANIFEST_URL, json=manifest)
    httpx_mock.add_response(url="https://logs.example.com/a.log", content=payload)
    httpx_mock.add_response(url="https://logs.example.com/b.log", content=payload)
    # Tick 2 : seul le manifest est consommé.
    httpx_mock.add_response(url=MANIFEST_URL, json=manifest)

    sess = metadata.create_session(label="http-delta", site_url="https://example.com")
    source = source_registry.create_source(
        project_id="proj-test",
        kind="http",
        name="delta",
        config={"manifest_url": MANIFEST_URL},
        default_session_id=sess.id,
    )

    from logs_analyzer.tasks.ingest_remote_task import ingest_remote_task

    r1 = ingest_remote_task(source.id)
    assert r1["files_pulled"] == 2
    assert r1["new_cursor"] == "b.log"

    r2 = ingest_remote_task(source.id)
    assert r2["files_pulled"] == 0
    assert r2["new_cursor"] == "b.log"


def test_http_manifest_invalid_json_records_error(
    tmp_data_dir: Path,
    _encryption_key: str,
    httpx_mock: HTTPXMock,
) -> None:
    httpx_mock.add_response(url=MANIFEST_URL, content=b"not-json")

    sess = metadata.create_session(label="http-bad", site_url="https://example.com")
    source = source_registry.create_source(
        project_id="proj-test",
        kind="http",
        name="bad-json",
        config={"manifest_url": MANIFEST_URL},
        default_session_id=sess.id,
    )
    from logs_analyzer.tasks.ingest_remote_task import ingest_remote_task

    result = ingest_remote_task(source.id)
    assert result == {"status": "failed", "error": "http_pull_failed"}
    assert source_registry.get_source(source.id).last_error is not None


def test_http_manifest_url_missing_validates_before_network(
    tmp_data_dir: Path,
    _encryption_key: str,
) -> None:
    sess = metadata.create_session(label="http-no-url", site_url="https://example.com")
    source = source_registry.create_source(
        project_id="proj-test",
        kind="http",
        name="no-url",
        config={"bearer_token": "x"},
        default_session_id=sess.id,
    )
    from logs_analyzer.tasks.ingest_remote_task import ingest_remote_task

    result = ingest_remote_task(source.id)
    assert result == {"status": "failed", "error": "http_pull_failed"}

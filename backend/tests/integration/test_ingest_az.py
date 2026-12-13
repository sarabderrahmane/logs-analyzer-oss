"""T-B-57 phase 4 — Ingestion Azure Blob via ``ingest_remote_task``.

Pas d'équivalent moto pour Azure (Azurite suppose un container Docker).
On monkeypatch ``_build_client`` avec un faux ``BlobServiceClient`` qui
implémente l'API minimale qu'on consomme :
``service.get_container_client(name).list_blobs(name_starts_with=...)``
+ ``container_client.download_blob(name).readinto(fh)``.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from logs_analyzer import metadata
from logs_analyzer.services import source_registry
from logs_analyzer.services.secret_box import generate_key


@dataclass
class _FakeBlobProperties:
    name: str


class _FakeStream:
    def __init__(self, content: bytes) -> None:
        self._content = content

    def readinto(self, fh: Any) -> int:
        fh.write(self._content)
        return len(self._content)


class _FakeContainer:
    def __init__(self, blobs: dict[str, bytes]) -> None:
        self._blobs = blobs

    def list_blobs(self, *, name_starts_with: str = "") -> Iterable[_FakeBlobProperties]:
        for name in self._blobs:
            if name.startswith(name_starts_with):
                yield _FakeBlobProperties(name=name)

    def download_blob(self, name: str) -> _FakeStream:
        return _FakeStream(self._blobs[name])


class _FakeService:
    def __init__(self, blobs: dict[str, bytes]) -> None:
        self._blobs = blobs

    def get_container_client(self, _container: str) -> _FakeContainer:
        return _FakeContainer(self._blobs)


@pytest.fixture
def _encryption_key(monkeypatch: pytest.MonkeyPatch, tmp_data_dir: Path) -> str:
    from logs_analyzer import config as config_mod

    key = generate_key()
    monkeypatch.setenv("LOG_SOURCES_ENCRYPTION_KEY", key)
    config_mod.get_settings.cache_clear()
    return key


def _patch_client(monkeypatch: pytest.MonkeyPatch, blobs: dict[str, bytes]) -> None:
    from logs_analyzer.connectors import az as az_connector

    def fake_build(_config: dict[str, Any]) -> _FakeService:
        return _FakeService(blobs)

    monkeypatch.setattr(az_connector, "_build_client", fake_build)


def _payload(logs_fixtures_dir: Path) -> bytes:
    return (logs_fixtures_dir / "apache_combined_sample.log").read_bytes()


def test_ingest_remote_task_pulls_from_azure(
    tmp_data_dir: Path,
    _encryption_key: str,
    logs_fixtures_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Trois blobs lex-ordered → 3 jobs ingest, cursor avancé."""
    payload = _payload(logs_fixtures_dir)
    _patch_client(
        monkeypatch,
        {
            "access/2026-05-20.log": payload,
            "access/2026-05-21.log": payload,
            "access/2026-05-22.log": payload,
        },
    )
    sess = metadata.create_session(label="az-test", site_url="https://example.com")
    source = source_registry.create_source(
        project_id="proj-test",
        kind="az",
        name="acme azure",
        config={
            "container": "logs",
            "account_url": "https://acme.blob.core.windows.net",
            "account_key": "fake-key",
            "prefix": "access/",
            "suffix": ".log",
        },
        default_session_id=sess.id,
    )

    from logs_analyzer.tasks.ingest_remote_task import ingest_remote_task

    result = ingest_remote_task(source.id)
    assert result["status"] == "done"
    assert result["files_pulled"] == 3
    assert result["jobs_enqueued"] == 3
    assert result["new_cursor"] == "access/2026-05-22.log"

    from logs_analyzer.storage import session_db_connection

    with session_db_connection(sess.id, read_only=True) as conn:
        count = conn.execute("SELECT COUNT(*) FROM log_hits").fetchone()[0]
    assert count > 0


def test_ingest_remote_task_az_delta_with_cursor(
    tmp_data_dir: Path,
    _encryption_key: str,
    logs_fixtures_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cursor avancé → 2ème tick ne re-télécharge pas les anciens blobs."""
    payload = _payload(logs_fixtures_dir)
    _patch_client(
        monkeypatch,
        {
            "a/20260520.log": payload,
            "a/20260521.log": payload,
            "a/20260522.log": payload,
        },
    )
    sess = metadata.create_session(label="az-delta", site_url="https://example.com")
    source = source_registry.create_source(
        project_id="proj-test",
        kind="az",
        name="delta",
        config={
            "container": "c",
            "account_url": "https://acme.blob.core.windows.net",
            "account_key": "k",
            "prefix": "a/",
            "suffix": ".log",
        },
        default_session_id=sess.id,
    )

    from logs_analyzer.tasks.ingest_remote_task import ingest_remote_task

    r1 = ingest_remote_task(source.id)
    assert r1["files_pulled"] == 3

    r2 = ingest_remote_task(source.id)
    assert r2["files_pulled"] == 0


def test_ingest_remote_task_az_suffix_filter(
    tmp_data_dir: Path,
    _encryption_key: str,
    logs_fixtures_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Blob non matching suffix → cursor avance, mais download skip."""
    payload = _payload(logs_fixtures_dir)
    _patch_client(
        monkeypatch,
        {
            "a/_MANIFEST": b"junk",
            "a/access.log": payload,
        },
    )
    sess = metadata.create_session(label="az-suffix", site_url="https://example.com")
    source = source_registry.create_source(
        project_id="proj-test",
        kind="az",
        name="suffix",
        config={
            "container": "c",
            "account_url": "https://acme.blob.core.windows.net",
            "account_key": "k",
            "prefix": "a/",
            "suffix": ".log",
        },
        default_session_id=sess.id,
    )

    from logs_analyzer.tasks.ingest_remote_task import ingest_remote_task

    result = ingest_remote_task(source.id)
    assert result["files_pulled"] == 1
    assert result["new_cursor"] == "a/access.log"


def test_az_config_requires_container_and_credentials(
    tmp_data_dir: Path,
    _encryption_key: str,
) -> None:
    """Pas de container → ValueError au pull. Recorded as last_error."""
    sess = metadata.create_session(label="az-bad", site_url="https://example.com")
    source = source_registry.create_source(
        project_id="proj-test",
        kind="az",
        name="no-container",
        config={"account_url": "https://acme.blob.core.windows.net"},
        default_session_id=sess.id,
    )
    from logs_analyzer.tasks.ingest_remote_task import ingest_remote_task

    result = ingest_remote_task(source.id)
    assert result == {"status": "failed", "error": "az_pull_failed"}
    assert source_registry.get_source(source.id).last_error is not None

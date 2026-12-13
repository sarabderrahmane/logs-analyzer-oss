"""T-B-57 phase 2 — Ingestion GCS via ``ingest_remote_task`` + client monkeypatché.

GCS n'a pas de fixture aussi propre que moto pour S3, et pulling un
``google-cloud-storage-emulator`` en CI Windows reste fragile. On
remplace donc ``_build_client`` par un fake qui implémente l'API
minimale qu'on consomme (``bucket().list_blobs(...)``,
``blob.download_to_filename(...)``).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from logs_analyzer import metadata
from logs_analyzer.services import source_registry
from logs_analyzer.services.secret_box import generate_key


@dataclass
class _FakeBlob:
    name: str
    content: bytes

    def download_to_filename(self, path: str) -> None:
        Path(path).write_bytes(self.content)


class _FakeBucket:
    def __init__(self, blobs: list[_FakeBlob]) -> None:
        self._blobs = sorted(blobs, key=lambda b: b.name)

    def list_blobs(
        self,
        *,
        prefix: str = "",
        max_results: int = 100,
        start_offset: str | None = None,
    ) -> list[_FakeBlob]:
        out = []
        for b in self._blobs:
            if not b.name.startswith(prefix):
                continue
            if start_offset is not None and b.name < start_offset:
                continue
            out.append(b)
            if len(out) >= max_results:
                break
        return out


class _FakeClient:
    def __init__(self, blobs: list[_FakeBlob]) -> None:
        self._blobs = blobs

    def bucket(self, name: str) -> _FakeBucket:
        return _FakeBucket(self._blobs)


@pytest.fixture
def _encryption_key(monkeypatch: pytest.MonkeyPatch, tmp_data_dir: Path) -> str:
    from logs_analyzer import config as config_mod

    key = generate_key()
    monkeypatch.setenv("LOG_SOURCES_ENCRYPTION_KEY", key)
    config_mod.get_settings.cache_clear()
    return key


def _patch_client(monkeypatch: pytest.MonkeyPatch, blobs: list[_FakeBlob]) -> None:
    from logs_analyzer.connectors import gcs as gcs_connector

    def fake_build(_config: dict[str, Any]) -> _FakeClient:
        return _FakeClient(blobs)

    monkeypatch.setattr(gcs_connector, "_build_client", fake_build)


def _payload(logs_fixtures_dir: Path) -> bytes:
    return (logs_fixtures_dir / "apache_combined_sample.log").read_bytes()


def test_ingest_remote_task_pulls_from_gcs(
    tmp_data_dir: Path,
    _encryption_key: str,
    logs_fixtures_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Trois blobs lex-ordered → 3 jobs ingest, cursor avancé."""
    payload = _payload(logs_fixtures_dir)
    _patch_client(
        monkeypatch,
        [
            _FakeBlob("access/2026-05-20.log", payload),
            _FakeBlob("access/2026-05-21.log", payload),
            _FakeBlob("access/2026-05-22.log", payload),
        ],
    )
    sess = metadata.create_session(label="gcs-test", site_url="https://example.com")
    source = source_registry.create_source(
        project_id="proj-test",
        kind="gcs",
        name="acme gcs",
        config={"bucket": "acme-logs", "prefix": "access/", "suffix": ".log"},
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


def test_ingest_remote_task_gcs_delta_with_cursor(
    tmp_data_dir: Path,
    _encryption_key: str,
    logs_fixtures_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cursor avancé → 2ème tick ne re-télécharge pas les anciens blobs."""
    payload = _payload(logs_fixtures_dir)
    _patch_client(
        monkeypatch,
        [
            _FakeBlob("a/20260520.log", payload),
            _FakeBlob("a/20260521.log", payload),
            _FakeBlob("a/20260522.log", payload),
        ],
    )
    sess = metadata.create_session(label="gcs-delta", site_url="https://example.com")
    source = source_registry.create_source(
        project_id="proj-test",
        kind="gcs",
        name="delta",
        config={"bucket": "b", "prefix": "a/", "suffix": ".log"},
        default_session_id=sess.id,
    )

    from logs_analyzer.tasks.ingest_remote_task import ingest_remote_task

    r1 = ingest_remote_task(source.id)
    assert r1["files_pulled"] == 3

    # 2ème tick → cursor a déjà été persisté ; aucun nouveau blob.
    r2 = ingest_remote_task(source.id)
    assert r2["files_pulled"] == 0


def test_ingest_remote_task_gcs_suffix_filter(
    tmp_data_dir: Path,
    _encryption_key: str,
    logs_fixtures_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Blob non matching suffix → cursor avance, mais download skip."""
    payload = _payload(logs_fixtures_dir)
    _patch_client(
        monkeypatch,
        [
            _FakeBlob("a/_MANIFEST", b"junk"),
            _FakeBlob("a/access.log", payload),
        ],
    )
    sess = metadata.create_session(label="gcs-suffix", site_url="https://example.com")
    source = source_registry.create_source(
        project_id="proj-test",
        kind="gcs",
        name="suffix",
        config={"bucket": "b", "prefix": "a/", "suffix": ".log"},
        default_session_id=sess.id,
    )

    from logs_analyzer.tasks.ingest_remote_task import ingest_remote_task

    result = ingest_remote_task(source.id)
    assert result["files_pulled"] == 1
    assert result["new_cursor"] == "a/access.log"


def test_gcs_config_requires_bucket(
    tmp_data_dir: Path,
    _encryption_key: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pas de bucket → ValueError au pull, recorded as last_error."""
    sess = metadata.create_session(label="gcs-bad", site_url="https://example.com")
    source = source_registry.create_source(
        project_id="proj-test",
        kind="gcs",
        name="no-bucket",
        config={"prefix": "a/"},
        default_session_id=sess.id,
    )
    from logs_analyzer.tasks.ingest_remote_task import ingest_remote_task

    result = ingest_remote_task(source.id)
    assert result == {"status": "failed", "error": "gcs_pull_failed"}
    assert source_registry.get_source(source.id).last_error is not None

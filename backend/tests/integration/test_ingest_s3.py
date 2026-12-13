"""T-B-57 — Ingestion S3 via ``ingest_remote_task`` + moto.

Acceptance criterion : "upload fichier moto S3 → ingest pull + insert."

On simule un bucket S3 avec moto (``mock_aws``), enregistre une log
source via le registry, déclenche :func:`ingest_remote_task` en mode
eager (Celery), puis vérifie que les hits ont été ingérés dans la DB
DuckDB de la session.
"""

from __future__ import annotations

import io
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

from logs_analyzer import metadata
from logs_analyzer.services import source_registry
from logs_analyzer.services.secret_box import generate_key


@pytest.fixture
def _encryption_key(monkeypatch: pytest.MonkeyPatch, tmp_data_dir: Path) -> str:
    """Fixe une clé Fernet pour le test + reset le cache settings."""
    from logs_analyzer import config as config_mod

    key = generate_key()
    monkeypatch.setenv("LOG_SOURCES_ENCRYPTION_KEY", key)
    config_mod.get_settings.cache_clear()
    return key


def _read_fixture(logs_fixtures_dir: Path, name: str) -> bytes:
    return (logs_fixtures_dir / name).read_bytes()


@mock_aws
def test_ingest_remote_task_pulls_from_s3_and_ingests(
    tmp_data_dir: Path,
    _encryption_key: str,
    logs_fixtures_dir: Path,
) -> None:
    bucket = "test-logs-bucket"

    # 1) Crée le bucket moto + upload un log fixture
    s3 = boto3.client("s3", region_name="us-east-1")
    s3.create_bucket(Bucket=bucket)
    payload = _read_fixture(logs_fixtures_dir, "apache_combined_sample.log")
    s3.upload_fileobj(io.BytesIO(payload), bucket, "access/2026-05-22.log")

    # 2) Session + source
    sess = metadata.create_session(label="s3-test", site_url="https://example.com")
    source = source_registry.create_source(
        project_id="proj-test",
        kind="s3",
        name="test bucket",
        config={"bucket": bucket, "region": "us-east-1"},
        default_session_id=sess.id,
    )

    # 3) Déclenche la task en mode eager (CELERY_TASK_ALWAYS_EAGER=true
    #    déjà posé par tmp_data_dir conftest).
    from logs_analyzer.tasks.ingest_remote_task import ingest_remote_task

    result = ingest_remote_task(source.id)

    assert result["status"] == "done"
    assert result["files_pulled"] == 1
    assert result["jobs_enqueued"] == 1
    assert result["bytes_downloaded"] > 0

    # 4) La task ingest est aussi eager → la DB session doit avoir des hits.
    from logs_analyzer.storage import session_db_connection

    with session_db_connection(sess.id, read_only=True) as conn:
        count = conn.execute("SELECT COUNT(*) FROM log_hits").fetchone()[0]
    assert count > 0, "no hits ingested from S3 file"

    # 5) Cursor avancé → second tick = no-op.
    fresh = source_registry.get_source(source.id)
    assert fresh.cursor == "access/2026-05-22.log"

    result2 = ingest_remote_task(source.id)
    assert result2["status"] == "done"
    assert result2["files_pulled"] == 0


@mock_aws
def test_ingest_remote_task_skips_when_no_target_session(
    tmp_data_dir: Path,
    _encryption_key: str,
) -> None:
    """Source sans ``default_session_id`` et sans override → skip explicite."""
    bucket = "no-target-bucket"
    s3 = boto3.client("s3", region_name="us-east-1")
    s3.create_bucket(Bucket=bucket)

    source = source_registry.create_source(
        project_id="proj-test",
        kind="s3",
        name="no-target",
        config={"bucket": bucket, "region": "us-east-1"},
        default_session_id=None,
    )

    from logs_analyzer.tasks.ingest_remote_task import ingest_remote_task

    result = ingest_remote_task(source.id)
    assert result == {"status": "skipped", "reason": "no_target_session"}


@mock_aws
def test_ingest_remote_task_filters_by_suffix(
    tmp_data_dir: Path,
    _encryption_key: str,
    logs_fixtures_dir: Path,
) -> None:
    """``suffix`` filtre côté Python ; les keys non matching avancent
    le cursor mais ne sont pas téléchargées."""
    bucket = "suffix-bucket"
    s3 = boto3.client("s3", region_name="us-east-1")
    s3.create_bucket(Bucket=bucket)
    payload = _read_fixture(logs_fixtures_dir, "apache_combined_sample.log")
    s3.upload_fileobj(io.BytesIO(b"junk"), bucket, "a/_SUCCESS")
    s3.upload_fileobj(io.BytesIO(payload), bucket, "a/access.log")

    sess = metadata.create_session(label="s3-filter", site_url="https://example.com")
    source = source_registry.create_source(
        project_id="proj-test",
        kind="s3",
        name="suffix",
        config={"bucket": bucket, "region": "us-east-1", "suffix": ".log"},
        default_session_id=sess.id,
    )

    from logs_analyzer.tasks.ingest_remote_task import ingest_remote_task

    result = ingest_remote_task(source.id)
    assert result["files_pulled"] == 1
    # Cursor avancé jusqu'au dernier key listé, même non matching.
    assert result["new_cursor"] == "a/access.log"


def test_create_source_refuses_without_encryption_key(
    tmp_data_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sans ``LOG_SOURCES_ENCRYPTION_KEY``, le registry refuse de stocker."""
    from logs_analyzer import config as config_mod
    from logs_analyzer.services.secret_box import EncryptionUnavailableError

    monkeypatch.delenv("LOG_SOURCES_ENCRYPTION_KEY", raising=False)
    config_mod.get_settings.cache_clear()

    with pytest.raises(EncryptionUnavailableError):
        source_registry.create_source(
            project_id="proj-test",
            kind="s3",
            name="no-key",
            config={"bucket": "b"},
        )


def test_decrypted_config_round_trip(
    tmp_data_dir: Path,
    _encryption_key: str,
) -> None:
    """Round-trip : config en clair → chiffrée → re-déchiffrée identique."""
    cfg = {
        "bucket": "b",
        "aws_access_key_id": "AKIA-FAKE-FOR-TEST",
        "aws_secret_access_key": "secret-shhh",
    }
    source = source_registry.create_source(
        project_id="proj-test",
        kind="s3",
        name="round-trip",
        config=cfg,
    )

    # Vue publique : pas de secrets, juste les clés.
    assert source.config_keys == ("aws_access_key_id", "aws_secret_access_key", "bucket")

    # Vue worker : config en clair.
    decrypted = source_registry.get_decrypted_config(source.id)
    assert decrypted == cfg

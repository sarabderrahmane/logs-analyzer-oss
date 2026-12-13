"""T-B-10 — Tests unitaires du module `jobs` (CRUD + state machine)."""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest

from logs_analyzer import jobs


def test_create_job_returns_uuid_id(tmp_data_dir: Path) -> None:
    j = jobs.create_job(
        session_id="abc",
        kind="ingest",
        file_name="x.log",
        file_path=str(tmp_data_dir / "x.log"),
    )
    # Doit être un UUID valide
    uuid.UUID(j.id)
    assert j.state == "queued"
    assert j.progress_pct == 0.0
    assert j.hits_processed == 0
    assert j.error is None
    assert j.session_id == "abc"


def test_get_job_returns_none_when_missing(tmp_data_dir: Path) -> None:
    assert jobs.get_job(str(uuid.uuid4())) is None


def test_get_job_round_trip(tmp_data_dir: Path) -> None:
    created = jobs.create_job(session_id="s1", kind="ingest")
    fetched = jobs.get_job(created.id)
    assert fetched is not None
    assert fetched.id == created.id
    assert fetched.session_id == "s1"


def test_update_job_state_transitions(tmp_data_dir: Path) -> None:
    j = jobs.create_job(session_id="s1", kind="ingest")
    jobs.update_job(j.id, state="running", progress_pct=25.0)
    after_running = jobs.get_job(j.id)
    assert after_running is not None
    assert after_running.state == "running"
    assert after_running.progress_pct == 25.0

    jobs.update_job(j.id, state="done", progress_pct=100.0, hits_processed=12345)
    after_done = jobs.get_job(j.id)
    assert after_done is not None
    assert after_done.state == "done"
    assert after_done.hits_processed == 12345


def test_update_job_rejects_unknown_field(tmp_data_dir: Path) -> None:
    j = jobs.create_job(session_id="s1", kind="ingest")
    with pytest.raises(ValueError, match="not updatable"):
        jobs.update_job(j.id, foo="bar")


def test_list_recent_jobs_orders_desc(tmp_data_dir: Path) -> None:
    ids = [jobs.create_job(session_id="s", kind="ingest").id for _ in range(5)]
    listed = jobs.list_recent_jobs(limit=3)
    assert len(listed) == 3
    # Le dernier créé doit apparaître en premier
    assert listed[0].id == ids[-1]

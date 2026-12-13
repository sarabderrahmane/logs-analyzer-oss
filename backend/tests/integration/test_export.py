"""T-B-33 — export CSV / Excel / Parquet."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

from fastapi.testclient import TestClient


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


def test_top_urls_export_csv(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/top-urls?format=csv")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/csv")
    text = res.text
    rows = list(csv.DictReader(io.StringIO(text)))
    assert len(rows) >= 1
    assert "url_path" in rows[0]
    assert "hits" in rows[0]


def test_top_urls_export_via_accept_header(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(
        f"/api/v1/sessions/{sid}/top-urls",
        headers={"Accept": "text/csv"},
    )
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/csv")


def test_top_urls_export_xlsx(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/top-urls?format=xlsx")
    assert res.status_code == 200
    # Magic bytes pour ZIP-like (xlsx = zip)
    assert res.content[:2] == b"PK"


def test_top_urls_export_parquet(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/top-urls?format=parquet")
    assert res.status_code == 200
    # Parquet magic = "PAR1"
    assert res.content[:4] == b"PAR1"


def test_top_urls_export_json(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/top-urls?format=json")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("application/json")
    rows = json.loads(res.text)
    assert len(rows) >= 1
    assert "url_path" in rows[0]


def test_async_top_urls_export_job_download_csv(
    client: TestClient,
    logs_fixtures_dir: Path,
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.post(
        f"/api/v1/sessions/{sid}/exports?resource=top-urls&format=csv&section=produits",
    )
    assert res.status_code == 202, res.text
    body = res.json()
    job_id = body["job_id"]
    assert body["download_url"].endswith(f"/exports/{job_id}/download")

    job_res = client.get(f"/api/v1/jobs/{job_id}")
    assert job_res.status_code == 200, job_res.text
    assert job_res.json()["state"] == "done"

    download = client.get(f"/api/v1/sessions/{sid}/exports/{job_id}/download")
    assert download.status_code == 200, download.text
    assert download.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(download.text)))
    assert rows
    assert all(row["url_path"].startswith("/produits") for row in rows)


def test_async_export_download_requires_done(
    client: TestClient,
    logs_fixtures_dir: Path,
) -> None:
    from logs_analyzer import jobs

    sid = _create_processed_session(client, logs_fixtures_dir)
    job = jobs.create_job(
        session_id=sid,
        kind="export",
        file_name="top-urls.csv",
        file_path=None,
    )
    res = client.get(f"/api/v1/sessions/{sid}/exports/{job.id}/download")
    assert res.status_code == 409


def test_async_export_retry_failed_job(
    client: TestClient,
    logs_fixtures_dir: Path,
) -> None:
    from logs_analyzer import jobs
    from logs_analyzer.services.export_jobs import ExportJobSpec, enqueue_export_job

    sid = _create_processed_session(client, logs_fixtures_dir)
    failed = enqueue_export_job(
        sid,
        ExportJobSpec(resource="top-urls", fmt="csv", bot_family="googlebot"),
    )
    jobs.update_job(failed.id, state="failed", error="temporary failure")

    retry = client.post(f"/api/v1/sessions/{sid}/exports/{failed.id}/retry")
    assert retry.status_code == 202, retry.text
    body = retry.json()
    assert body["job_id"] != failed.id
    assert body["poll_url"].startswith("/api/v1/jobs/")

    retried = client.get(f"/api/v1/jobs/{body['job_id']}")
    assert retried.status_code == 200, retried.text
    assert retried.json()["state"] == "done"

    download = client.get(
        f"/api/v1/sessions/{sid}/exports/{body['job_id']}/download",
    )
    assert download.status_code == 200, download.text
    assert download.headers["content-type"].startswith("text/csv")


def test_async_export_delete_done_job(
    client: TestClient,
    logs_fixtures_dir: Path,
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.post(f"/api/v1/sessions/{sid}/exports?resource=top-urls&format=csv")
    assert res.status_code == 202, res.text
    job_id = res.json()["job_id"]

    delete = client.delete(f"/api/v1/sessions/{sid}/exports/{job_id}")
    assert delete.status_code == 204, delete.text

    job_res = client.get(f"/api/v1/jobs/{job_id}")
    assert job_res.status_code == 404
    download = client.get(f"/api/v1/sessions/{sid}/exports/{job_id}/download")
    assert download.status_code == 404


def test_async_export_delete_running_job_is_rejected(
    client: TestClient,
    logs_fixtures_dir: Path,
) -> None:
    from logs_analyzer import jobs

    sid = _create_processed_session(client, logs_fixtures_dir)
    job = jobs.create_job(
        session_id=sid,
        kind="export",
        file_name="top-urls.csv",
        file_path=None,
    )
    jobs.update_job(job.id, state="running", progress_pct=25)

    res = client.delete(f"/api/v1/sessions/{sid}/exports/{job.id}")
    assert res.status_code == 409


def test_invalid_format_returns_422(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/top-urls?format=yaml")
    assert res.status_code == 422


def test_orphans_export_csv(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/orphans?format=csv")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/csv")


def test_sample_hits_export_csv(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/sample-hits?format=csv&limit=10")
    assert res.status_code == 200
    text = res.text
    rows = list(csv.DictReader(io.StringIO(text)))
    assert len(rows) >= 1
    assert "client_ip" in rows[0]


def test_no_format_returns_json(client: TestClient, logs_fixtures_dir: Path) -> None:
    """Garantit la rétrocompat : sans `format`, on retourne du JSON normal."""
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/top-urls")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("application/json")
    body = res.json()
    assert "items" in body


def test_csv_export_escapes_formula_injection(
    client: TestClient,
    logs_fixtures_dir: Path,
) -> None:
    """CSV cells starting with =, +, -, @, tab or CR must be neutralised
    so Excel/Sheets/Calc don't interpret them as formulas. Hits log are
    user-controllable (URL paths, user agents) — a crafted log line could
    embed ``=cmd|...`` and trigger code execution at CSV open time."""
    from logs_analyzer.api._export import _csv_safe_value

    assert _csv_safe_value("=cmd|'/c calc'!A1") == "'=cmd|'/c calc'!A1"
    assert _csv_safe_value("+1+2") == "'+1+2"
    assert _csv_safe_value("-SUM(A1)") == "'-SUM(A1)"
    assert _csv_safe_value("@import") == "'@import"
    assert _csv_safe_value("\tdrop") == "'\tdrop"
    # Valeurs sûres : pas de modification.
    assert _csv_safe_value("/path/to/url") == "/path/to/url"
    assert _csv_safe_value("Hello world") == "Hello world"
    assert _csv_safe_value(42) == 42
    assert _csv_safe_value(None) is None


def test_create_export_job_returns_503_when_celery_dispatch_fails(
    client: TestClient,
    logs_fixtures_dir: Path,
    monkeypatch,
) -> None:
    """Si le broker Celery est down, on ne doit PAS renvoyer 202 + job
    queued à vie. On marque le job failed et on renvoie 503 explicite."""
    from logs_analyzer.tasks import export_task as export_task_mod

    sid = _create_processed_session(client, logs_fixtures_dir)

    def _broken_delay(*args, **kwargs):
        raise ConnectionError("redis broker unreachable")

    monkeypatch.setattr(export_task_mod.export_task, "delay", _broken_delay)

    res = client.post(f"/api/v1/sessions/{sid}/exports?resource=top-urls&format=csv")
    assert res.status_code == 503, res.text
    body = res.json()
    # Le ErrorResponse hisse les détails string dans detail.value
    # (cf api/_errors.py::_detail_to_dict).
    haystack = f"{body.get('message') or ''} {body.get('detail') or ''}".lower()
    assert "queue unavailable" in haystack
    # Le job a été marqué failed côté DB (vérification end-to-end).
    from logs_analyzer import jobs

    failed_jobs = [
        job
        for job in jobs.list_recent_jobs(limit=20)
        if job.session_id == sid and job.kind == "export" and job.state == "failed"
    ]
    assert len(failed_jobs) >= 1, "le dispatch failure aurait dû marquer le job en 'failed'"

"""Integration tests for /api/v1/sessions/{id}/log-manager (Phase D)."""

from __future__ import annotations

import io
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


def test_log_manager_lists_ingest_files(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/log-manager")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["total"] >= 1
    item = body["items"][0]
    assert item["file_name"]
    assert item["status"] == "processed"
    assert item["detected_format"] == "apache_combined"
    assert item["timezone_assumed"]
    assert item["parsed_hits"] > 0
    assert item["total_lines"] >= item["parsed_hits"]
    assert "error_rate" in item
    assert body["aggregate_total_lines"] >= body["aggregate_parsed_hits"]


def test_log_manager_records_parse_errors(client: TestClient, logs_fixtures_dir: Path) -> None:
    """Upload mixed file (valid + invalid lines) → errors visible via API."""
    res = client.post(
        "/api/v1/sessions",
        json={"label": "L", "site_url": "https://example.com"},
    )
    sid = res.json()["id"]
    valid_lines = [
        f'127.0.0.1 - - [10/Apr/2026:13:55:{i:02d} +0000] "GET /p{i} HTTP/1.1" 200 100 "-" "UA"\n'
        for i in range(40)
    ]
    text = (
        "".join(valid_lines[:20])
        + "totally broken line not apache\n"
        + "".join(valid_lines[20:30])
        + "another not-a-log-line\n"
        + "".join(valid_lines[30:])
    )
    upload = client.post(
        f"/api/v1/sessions/{sid}/upload",
        files={"file": ("x.log", io.BytesIO(text.encode()), "text/plain")},
    )
    assert upload.status_code == 202

    files = client.get(f"/api/v1/sessions/{sid}/log-manager").json()
    assert files["aggregate_rejected_lines"] >= 2
    file_id = files["items"][0]["id"]
    errors = client.get(
        f"/api/v1/sessions/{sid}/log-manager/errors?ingest_file_id={file_id}"
    ).json()
    assert len(errors) >= 2
    assert all("raw_line" in e for e in errors)


def test_log_manager_empty_session_returns_zero(client: TestClient) -> None:
    """Session sans upload → liste vide, agrégats à 0."""
    res = client.post(
        "/api/v1/sessions",
        json={"label": "L", "site_url": "https://example.com"},
    )
    sid = res.json()["id"]
    body = client.get(f"/api/v1/sessions/{sid}/log-manager").json()
    assert body["total"] == 0
    assert body["aggregate_parsed_hits"] == 0
    assert body["aggregate_rejected_lines"] == 0

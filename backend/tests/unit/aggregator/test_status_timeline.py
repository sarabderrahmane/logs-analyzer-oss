"""T-B-32 — pivot status codes timeline (jour / heure)."""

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


def test_status_timeline_day_default(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/status-codes/timeline")
    assert res.status_code == 200
    body = res.json()
    assert isinstance(body, list)
    assert len(body) >= 1
    pt = body[0]
    # Format YYYY-MM-DD strict
    assert len(pt["bucket_ts"]) == 10
    # Somme = total
    s = pt["http_2xx"] + pt["http_3xx"] + pt["http_4xx"] + pt["http_5xx"]
    assert s == pt["total"]


def test_status_timeline_hour_granularity(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/status-codes/timeline?bucket=hour")
    assert res.status_code == 200
    body = res.json()
    assert len(body) >= 1
    # YYYY-MM-DDTHH:00 → 16 chars
    assert len(body[0]["bucket_ts"]) == 16
    assert body[0]["bucket_ts"].endswith(":00")


def test_status_timeline_invalid_bucket_returns_422(
    client: TestClient, logs_fixtures_dir: Path
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/status-codes/timeline?bucket=week")
    assert res.status_code == 422


def test_status_timeline_409_if_unprocessed(client: TestClient) -> None:
    res = client.post(
        "/api/v1/sessions",
        json={"label": "L", "site_url": "https://example.com"},
    )
    sid = res.json()["id"]
    res = client.get(f"/api/v1/sessions/{sid}/status-codes/timeline")
    assert res.status_code == 409


def test_status_timeline_filtered_by_section(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(
        f"/api/v1/sessions/{sid}/status-codes/timeline?section=produits",
    )
    assert res.status_code == 200

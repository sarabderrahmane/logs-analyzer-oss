"""T-B-46 — endpoint /sessions/{id}/diff."""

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


def test_diff_basic_hits(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(
        f"/api/v1/sessions/{sid}/diff?from_a=2026-04-09&to_a=2026-04-10&from_b=2026-04-10&to_b=2026-04-11"
    )
    assert res.status_code == 200
    body = res.json()
    assert body["dimension"] == "hits"
    assert "rows" in body
    assert body["period_a"]["from"] == "2026-04-09"


def test_diff_invalid_dimension_422(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(
        f"/api/v1/sessions/{sid}/diff?dimension=foo&from_a=2026-04-01&to_a=2026-04-02&from_b=2026-04-03&to_b=2026-04-04"
    )
    assert res.status_code == 422


def test_diff_invalid_order_422(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(
        f"/api/v1/sessions/{sid}/diff?from_a=2026-04-10&to_a=2026-04-01&from_b=2026-04-03&to_b=2026-04-04"
    )
    assert res.status_code == 422


def test_diff_status_5xx_dimension(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(
        f"/api/v1/sessions/{sid}/diff?dimension=status_5xx&from_a=2026-04-09&to_a=2026-04-10&from_b=2026-04-10&to_b=2026-04-11"
    )
    assert res.status_code == 200


def test_diff_409_if_unprocessed(client: TestClient) -> None:
    res = client.post(
        "/api/v1/sessions",
        json={"label": "L", "site_url": "https://example.com"},
    )
    sid = res.json()["id"]
    res = client.get(
        f"/api/v1/sessions/{sid}/diff?from_a=2026-04-01&to_a=2026-04-02&from_b=2026-04-03&to_b=2026-04-04"
    )
    assert res.status_code == 409


def test_diff_avg_ttfb_dimension(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(
        f"/api/v1/sessions/{sid}/diff?dimension=avg_ttfb&from_a=2026-04-09&to_a=2026-04-10&from_b=2026-04-10&to_b=2026-04-11"
    )
    assert res.status_code == 200

"""T-B-30 — comparaison de periodes (?from=&to=&compare_to=)."""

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


def test_stats_no_compare_returns_summary(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/stats")
    assert res.status_code == 200
    body = res.json()
    # Réponse classique : pas de "current/previous"
    assert "total_hits" in body


def test_stats_with_period_window(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    # Le log fixture est sur 2026-04-10. On filtre sur ce jour.
    res = client.get(
        f"/api/v1/sessions/{sid}/stats?from=2026-04-10&to=2026-04-10",
    )
    assert res.status_code == 200
    body = res.json()
    assert body["total_hits"] >= 1


def test_stats_compare_returns_delta(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(
        f"/api/v1/sessions/{sid}/stats"
        "?from=2026-04-10&to=2026-04-10"
        "&compare_to=2026-04-08:2026-04-09",
    )
    assert res.status_code == 200
    body = res.json()
    assert "current" in body
    assert "previous" in body
    assert "delta_pct" in body
    assert body["current"]["total_hits"] >= 1
    # Période previous est dans le vide (pas de logs ce jour-là), donc 0 hits.
    assert body["previous"]["total_hits"] == 0


def test_stats_compare_overlap_returns_422(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(
        f"/api/v1/sessions/{sid}/stats"
        "?from=2026-04-10&to=2026-04-15"
        "&compare_to=2026-04-12:2026-04-20",
    )
    assert res.status_code == 422


def test_stats_invalid_date_returns_422(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/stats?from=04/10/2026&to=2026-04-15")
    assert res.status_code == 422


def test_stats_compare_missing_separator_returns_422(
    client: TestClient, logs_fixtures_dir: Path
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/stats?compare_to=2026-04-08")
    assert res.status_code == 422


def test_stats_from_only_without_to_returns_422(
    client: TestClient, logs_fixtures_dir: Path
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/stats?from=2026-04-10")
    assert res.status_code == 422

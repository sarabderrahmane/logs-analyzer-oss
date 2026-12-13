"""T-B-42 — GET /sessions/{id}/ai-bots/spoof-radar."""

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


def test_spoof_radar_basic(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/ai-bots/spoof-radar")
    assert res.status_code == 200
    body = res.json()
    assert "suspects" in body
    assert "total_suspect_hits" in body
    # Le fixture a 1 GPTBot 192.0.2.10 (hors range OpenAI), 1 ClaudeBot
    # 192.0.2.11 (sans range public, donc pas signal #1), 1 PerplexityBot
    # 192.0.2.12 hors range Perplexity. ip_ranges_cache vide en tests, donc
    # toutes les familles avec ranges publics se font tag.
    families = {s["family"] for s in body["suspects"]}
    # Au moins gptbot doit etre present (range OpenAI publi)
    assert "gptbot" in families or "perplexitybot" in families


def test_spoof_radar_top_param_caps(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/ai-bots/spoof-radar?top=1")
    assert res.status_code == 200
    body = res.json()
    assert len(body["suspects"]) <= 1


def test_spoof_radar_top_too_large_422(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/ai-bots/spoof-radar?top=10000")
    assert res.status_code == 422


def test_spoof_radar_409_if_unprocessed(client: TestClient) -> None:
    res = client.post(
        "/api/v1/sessions",
        json={"label": "L", "site_url": "https://example.com"},
    )
    sid = res.json()["id"]
    res = client.get(f"/api/v1/sessions/{sid}/ai-bots/spoof-radar")
    assert res.status_code == 409


def test_spoof_radar_score_bounds(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/ai-bots/spoof-radar")
    body = res.json()
    for s in body["suspects"]:
        assert 0 < s["score"] <= 100
        assert isinstance(s["reasons"], list)
        assert s["reasons"]  # at least 1 reason

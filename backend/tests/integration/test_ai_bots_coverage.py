"""T-B-39 — endpoints /sessions/{id}/ai-bots/coverage et /timeline."""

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


def test_ai_coverage_basic(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/ai-bots/coverage")
    assert res.status_code == 200
    body = res.json()
    assert "families" in body
    assert "googlebot_hits" in body
    assert "total_ai_hits" in body
    # apache_combined_sample.log : 1 hit GPTBot + 1 ClaudeBot + 1 PerplexityBot
    families = {f["family"] for f in body["families"]}
    assert "gptbot" in families
    assert "claudebot" in families
    assert "perplexitybot" in families
    # Googlebot baseline > 0 → ratio_vs_googlebot non None
    for f in body["families"]:
        assert f["ratio_vs_googlebot"] is not None
        assert isinstance(f["top_templates"], list)
        assert f["url_count"] >= 1
        assert f["hits"] >= 1


def test_ai_coverage_409_if_unprocessed(client: TestClient) -> None:
    res = client.post(
        "/api/v1/sessions",
        json={"label": "L", "site_url": "https://example.com"},
    )
    sid = res.json()["id"]
    res = client.get(f"/api/v1/sessions/{sid}/ai-bots/coverage")
    assert res.status_code == 409


def test_ai_coverage_404_if_invalid_session(client: TestClient) -> None:
    res = client.get("/api/v1/sessions/00000000-0000-0000-0000-000000000000/ai-bots/coverage")
    assert res.status_code == 404


def test_ai_coverage_top_templates_capped(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/ai-bots/coverage?top_templates=51")
    assert res.status_code == 422


def test_ai_timeline_day(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/ai-bots/timeline")
    assert res.status_code == 200
    body = res.json()
    assert isinstance(body, list)
    if body:
        # Format YYYY-MM-DD
        assert len(body[0]["bucket_ts"]) == 10
        # Au moins 1 famille présente (gptbot/claudebot/perplexitybot)
        keys = set(body[0].keys()) - {"bucket_ts"}
        assert keys


def test_ai_timeline_hour(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/ai-bots/timeline?bucket=hour")
    assert res.status_code == 200
    body = res.json()
    if body:
        assert len(body[0]["bucket_ts"]) == 16


def test_ai_timeline_invalid_bucket(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/ai-bots/timeline?bucket=week")
    assert res.status_code == 422


def test_geo_score_basic(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/geo-score")
    assert res.status_code == 200
    body = res.json()
    assert "score" in body
    assert 0 <= body["score"] <= 100
    assert "breakdown" in body
    assert "googlebot_baseline" in body
    assert isinstance(body["top_urls_geo"], list)
    # No chatgpt_user / oai_searchbot / claude_user / perplexity_user dans
    # le fixture → score = 0
    assert body["score"] == 0

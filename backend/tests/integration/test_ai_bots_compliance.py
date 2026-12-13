"""T-B-40 — POST /sessions/{id}/ai-bots/compliance."""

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


def test_compliance_with_robots_content_detects_violations(
    client: TestClient, logs_fixtures_dir: Path
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    # Le fixture a 1 hit ClaudeBot sur /robots.txt et 1 hit GPTBot sur /produits/inexistant
    robots = (
        "User-agent: ClaudeBot\nDisallow: /robots.txt\n\nUser-agent: GPTBot\nDisallow: /produits/\n"
    )
    res = client.post(
        f"/api/v1/sessions/{sid}/ai-bots/compliance",
        json={"robots_content": robots},
    )
    assert res.status_code == 200
    body = res.json()
    rows = {r["family"]: r for r in body["rows"]}
    # claudebot a hit /robots.txt -> 1 violation
    assert rows["claudebot"]["violations"] >= 1
    assert "/robots.txt" in rows["claudebot"]["sample_violation_urls"]
    # gptbot a hit /produits/inexistant -> 1 violation (Disallow /produits/)
    assert rows["gptbot"]["violations"] >= 1


def test_compliance_no_violations_when_no_disallow(
    client: TestClient, logs_fixtures_dir: Path
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.post(
        f"/api/v1/sessions/{sid}/ai-bots/compliance",
        json={"robots_content": "User-agent: *\nAllow: /\n"},
    )
    assert res.status_code == 200
    for r in res.json()["rows"]:
        assert r["violations"] == 0


def test_compliance_missing_input_returns_422(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.post(
        f"/api/v1/sessions/{sid}/ai-bots/compliance",
        json={},
    )
    assert res.status_code == 422


def test_compliance_409_if_unprocessed(client: TestClient) -> None:
    res = client.post(
        "/api/v1/sessions",
        json={"label": "L", "site_url": "https://example.com"},
    )
    sid = res.json()["id"]
    res = client.post(
        f"/api/v1/sessions/{sid}/ai-bots/compliance",
        json={"robots_content": "User-agent: *\nDisallow: /"},
    )
    assert res.status_code == 409

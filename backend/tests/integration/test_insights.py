"""T-B-43 — endpoints /sessions/{id}/insights et :run."""

from __future__ import annotations

import io
from pathlib import Path

from fastapi.testclient import TestClient

from logs_analyzer.api.insights import _matches_segment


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


def test_insights_list_empty_initially(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/insights")
    assert res.status_code == 200
    body = res.json()
    assert body["items"] == []
    assert body["total"] == 0


def test_insights_run_then_list(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.post(f"/api/v1/sessions/{sid}/insights:run")
    assert res.status_code == 200
    body = res.json()
    assert body["patterns_executed"] >= 6
    # Le fixture est petit (10 lignes) — orphan_burst pourrait fire.
    # On valide juste que le flow ne crashe pas.
    items = body["items"]
    for item in items:
        assert item["severity"] in ("critical", "major", "minor", "info")
        assert item["pattern"]
        assert item["title"]

    # Refetch via GET
    res2 = client.get(f"/api/v1/sessions/{sid}/insights")
    assert res2.status_code == 200
    assert res2.json()["total"] == body["total"]


def test_insights_409_if_unprocessed(client: TestClient) -> None:
    res = client.post(
        "/api/v1/sessions",
        json={"label": "L", "site_url": "https://example.com"},
    )
    sid = res.json()["id"]
    res = client.get(f"/api/v1/sessions/{sid}/insights")
    assert res.status_code == 409


def test_insights_404(client: TestClient) -> None:
    res = client.get("/api/v1/sessions/00000000-0000-0000-0000-000000000000/insights")
    assert res.status_code == 404


def test_insights_run_replaces_old(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res1 = client.post(f"/api/v1/sessions/{sid}/insights:run")
    res2 = client.post(f"/api/v1/sessions/{sid}/insights:run")
    # Same session → re-run replaces, donc le total est le même
    assert res1.json()["total"] == res2.json()["total"]


def test_insights_sorted_by_severity_desc(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    client.post(f"/api/v1/sessions/{sid}/insights:run")
    res = client.get(f"/api/v1/sessions/{sid}/insights")
    items = res.json()["items"]
    rank = {"critical": 3, "major": 2, "minor": 1, "info": 0}
    if len(items) >= 2:
        for i in range(len(items) - 1):
            assert rank[items[i]["severity"]] >= rank[items[i + 1]["severity"]]


def test_insight_status_persists_across_rerun(
    client: TestClient,
    logs_fixtures_dir: Path,
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    body = client.post(f"/api/v1/sessions/{sid}/insights:run").json()
    if body["total"] == 0:
        return
    key = body["items"][0]["insight_key"]

    res = client.put(
        f"/api/v1/sessions/{sid}/insights/{key}/status",
        json={"status": "resolved", "note": "done"},
    )
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "resolved"

    client.post(f"/api/v1/sessions/{sid}/insights:run")
    items = client.get(f"/api/v1/sessions/{sid}/insights").json()["items"]
    match = [item for item in items if item["insight_key"] == key]
    assert match
    assert match[0]["status"] == "resolved"
    assert match[0]["status_note"] == "done"


def test_bulk_insight_status_update(
    client: TestClient,
    logs_fixtures_dir: Path,
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    body = client.post(f"/api/v1/sessions/{sid}/insights:run").json()
    keys = [item["insight_key"] for item in body["items"][:2]]
    if not keys:
        return

    res = client.put(
        f"/api/v1/sessions/{sid}/insights/statuses",
        json={"insight_keys": keys, "status": "ignored", "note": "bulk reviewed"},
    )
    assert res.status_code == 200, res.text
    payload = res.json()
    assert payload["updated"] == len(keys)
    assert {item["insight_key"] for item in payload["items"]} == set(keys)
    assert {item["status"] for item in payload["items"]} == {"ignored"}

    listed = client.get(f"/api/v1/sessions/{sid}/insights").json()["items"]
    updated = [item for item in listed if item["insight_key"] in keys]
    assert len(updated) == len(keys)
    assert {item["status"] for item in updated} == {"ignored"}
    assert {item["status_note"] for item in updated} == {"bulk reviewed"}

    missing = client.put(
        f"/api/v1/sessions/{sid}/insights/statuses",
        json={"insight_keys": ["missing-key"], "status": "resolved"},
    )
    assert missing.status_code == 404
    assert missing.json()["detail"]["missing_count"] == 1


def test_action_plan_segment_matcher_filters_evidence() -> None:
    item = {
        "evidence": {
            "bot_family": "googlebot",
            "template": "product",
            "statuses": [{"crawl_status": 404}],
            "sample_pages": [
                {"url": "/produits/a", "indexable": False},
                {"url_path": "/produits/b", "indexable": False},
            ],
        }
    }

    assert _matches_segment(
        item,
        bot_family="googlebot",
        section="produits",
        template="product",
        status_min=400,
        status_max=499,
        indexable=False,
    )
    assert not _matches_segment(item, section="blog")
    assert not _matches_segment(item, status_min=500, status_max=599)
    assert not _matches_segment(item, template_regex="^category$")

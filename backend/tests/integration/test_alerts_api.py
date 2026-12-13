"""Integration tests for /api/v1/alerts (Phase F)."""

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


def test_create_list_get_delete_alert(client: TestClient) -> None:
    res = client.post(
        "/api/v1/alerts",
        json={
            "name": "no logs",
            "kind": "no_new_logs_h",
            "threshold": 0.0,
            "window_hours": 1,
        },
    )
    assert res.status_code == 201, res.text
    rule = res.json()
    rid = rule["id"]
    assert rule["name"] == "no logs"

    listing = client.get("/api/v1/alerts").json()
    assert any(r["id"] == rid for r in listing["items"])

    detail = client.get(f"/api/v1/alerts/{rid}").json()
    assert detail["rule"]["id"] == rid
    assert detail["triggers"] == []

    deleted = client.delete(f"/api/v1/alerts/{rid}")
    assert deleted.status_code == 204

    listing2 = client.get("/api/v1/alerts").json()
    assert all(r["id"] != rid for r in listing2["items"])


def test_create_invalid_kind_returns_422(client: TestClient) -> None:
    res = client.post(
        "/api/v1/alerts",
        json={"name": "x", "kind": "bogus", "threshold": 0.0},
    )
    assert res.status_code == 422


def test_create_alert_rejects_private_webhook_url(client: TestClient) -> None:
    res = client.post(
        "/api/v1/alerts",
        json={
            "name": "x",
            "kind": "no_new_logs_h",
            "threshold": 0.0,
            "webhook_url": "http://127.0.0.1/hook",
        },
    )
    assert res.status_code == 422


def test_evaluate_endpoint_fires_when_no_logs(client: TestClient, logs_fixtures_dir: Path) -> None:
    # Crée une session SANS upload → aucun hit dans la fenêtre
    res = client.post(
        "/api/v1/sessions",
        json={"label": "L", "site_url": "https://example.com"},
    )
    sid = res.json()["id"]

    rule_res = client.post(
        "/api/v1/alerts",
        json={
            "name": "no logs",
            "kind": "no_new_logs_h",
            "threshold": 0.0,
            "window_hours": 1,
            "target_session_id": sid,
            # Pas de webhook → delivery skipped
        },
    )
    rid = rule_res.json()["id"]

    eval_res = client.post(f"/api/v1/alerts/{rid}/evaluate")
    assert eval_res.status_code == 200
    body = eval_res.json()
    # Pas de DuckDB session → reason = "session db missing"
    assert body["triggered"] is False
    assert "session db missing" in body["reason"]


def test_evaluate_endpoint_fires_with_recent_logs(
    client: TestClient, logs_fixtures_dir: Path
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    # Le sample log est en 2026-04-10, donc avec window_hours=1 et la date actuelle
    # 2026-05-01, on n'a pas de hit dans la fenêtre → no_new_logs déclenche.
    rule_res = client.post(
        "/api/v1/alerts",
        json={
            "name": "no recent logs",
            "kind": "no_new_logs_h",
            "threshold": 0.0,
            "window_hours": 1,
            "target_session_id": sid,
        },
    )
    rid = rule_res.json()["id"]

    eval_res = client.post(f"/api/v1/alerts/{rid}/evaluate")
    assert eval_res.status_code == 200
    body = eval_res.json()
    assert body["triggered"] is True
    assert body["delivered"] is True
    assert body["delivery_status"] == "skipped:no_channel"


def test_patch_alert(client: TestClient) -> None:
    res = client.post(
        "/api/v1/alerts",
        json={
            "name": "x",
            "kind": "no_new_logs_h",
            "threshold": 0.0,
            "window_hours": 1,
        },
    )
    rid = res.json()["id"]

    patched = client.patch(
        f"/api/v1/alerts/{rid}",
        json={"name": "renamed", "enabled": False},
    )
    assert patched.status_code == 200
    body = patched.json()
    assert body["name"] == "renamed"
    assert body["enabled"] is False


def test_triggers_endpoint_returns_history(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    rule_res = client.post(
        "/api/v1/alerts",
        json={
            "name": "x",
            "kind": "no_new_logs_h",
            "threshold": 0.0,
            "window_hours": 1,
            "target_session_id": sid,
            "cooldown_minutes": 0,  # autorise re-fire immediat
        },
    )
    rid = rule_res.json()["id"]

    client.post(f"/api/v1/alerts/{rid}/evaluate")
    client.post(f"/api/v1/alerts/{rid}/evaluate")

    triggers = client.get(f"/api/v1/alerts/{rid}/triggers").json()
    assert len(triggers) == 2
    for t in triggers:
        assert t["rule_id"] == rid
        assert t["payload"]


def test_unknown_alert_returns_404(client: TestClient) -> None:
    res = client.get("/api/v1/alerts/00000000-0000-0000-0000-000000000000")
    assert res.status_code == 404


def test_anomaly_kind_accepted_and_evaluable(client: TestClient, logs_fixtures_dir: Path) -> None:
    """Phase 6.4 — la nouvelle règle d'anomalie passe création + évaluation."""
    sid = _create_processed_session(client, logs_fixtures_dir)
    rule_res = client.post(
        "/api/v1/alerts",
        json={
            "name": "chute de crawl",
            "kind": "googlebot_crawl_anomaly",
            "threshold": 2.0,
            "window_hours": 24,
            "target_session_id": sid,
        },
    )
    assert rule_res.status_code == 201, rule_res.text
    rid = rule_res.json()["id"]

    eval_res = client.post(f"/api/v1/alerts/{rid}/evaluate")
    assert eval_res.status_code == 200, eval_res.text
    body = eval_res.json()
    # Fixture = un seul jour de logs → pas de baseline même-jour-de-semaine.
    assert body["triggered"] is False
    assert "insufficient_baseline" in body["reason"]


def test_ack_resolve_workflow(client: TestClient, logs_fixtures_dir: Path) -> None:
    """Phase 6.4 — accusé de réception + résolution manuelle via l'API."""
    # Session sans DuckDB → no_new_logs déclenche à l'évaluation.
    res = client.post(
        "/api/v1/sessions",
        json={"label": "L", "site_url": "https://example.com"},
    )
    sid = res.json()["id"]
    from logs_analyzer.storage import init_db

    init_db(sid)
    rule_res = client.post(
        "/api/v1/alerts",
        json={
            "name": "ack flow",
            "kind": "no_new_logs_h",
            "threshold": 0.0,
            "window_hours": 1,
            "target_session_id": sid,
            "cooldown_minutes": 0,
        },
    )
    rid = rule_res.json()["id"]

    # Déclenche → firing.
    assert client.post(f"/api/v1/alerts/{rid}/evaluate").json()["triggered"] is True
    assert client.get(f"/api/v1/alerts/{rid}").json()["rule"]["last_state"] == "firing"

    # Ack → acked_at renseigné, l'UI expose l'état.
    acked = client.post(f"/api/v1/alerts/{rid}/ack")
    assert acked.status_code == 200
    assert acked.json()["acked_at"] is not None

    # Ré-évaluation → supprimée par l'ack (aucun nouveau trigger).
    before = len(client.get(f"/api/v1/alerts/{rid}/triggers").json())
    client.post(f"/api/v1/alerts/{rid}/evaluate")
    after = len(client.get(f"/api/v1/alerts/{rid}/triggers").json())
    assert after == before

    # Résolution manuelle → ok + resolved_by, ack effacé.
    resolved = client.post(f"/api/v1/alerts/{rid}/resolve")
    assert resolved.status_code == 200
    body = resolved.json()
    assert body["last_state"] == "ok"
    assert body["resolved_at"] is not None
    assert body["acked_at"] is None


def test_ack_unknown_alert_is_404(client: TestClient) -> None:
    res = client.post("/api/v1/alerts/00000000-0000-0000-0000-000000000000/ack")
    assert res.status_code == 404


def test_segment_scoped_alert_create(client: TestClient) -> None:
    """Phase 6.4 — une règle peut référencer un segment via l'API."""
    res = client.post(
        "/api/v1/sessions",
        json={"label": "L", "site_url": "https://example.com"},
    )
    sid = res.json()["id"]
    seg = client.post(
        f"/api/v1/sessions/{sid}/segments",
        json={"name": "produit", "scope": "session", "params": {"section": "produit"}},
    )
    assert seg.status_code == 201, seg.text
    seg_id = seg.json()["id"]

    rule = client.post(
        "/api/v1/alerts",
        json={
            "name": "5xx produit",
            "kind": "googlebot_5xx_pct",
            "threshold": 10.0,
            "window_hours": 24,
            "target_session_id": sid,
            "segment_id": seg_id,
        },
    )
    assert rule.status_code == 201, rule.text
    assert rule.json()["segment_id"] == seg_id
    # Le détail expose bien le segment ciblé.
    detail = client.get(f"/api/v1/alerts/{rule.json()['id']}").json()
    assert detail["rule"]["segment_id"] == seg_id

"""T-B-23 — PATCH /api/sessions/{id}."""

from __future__ import annotations

from fastapi.testclient import TestClient

from logs_analyzer import audit


def _create(client: TestClient) -> str:
    res = client.post(
        "/api/v1/sessions",
        json={"label": "L", "site_url": "https://x.fr"},
    )
    assert res.status_code == 201
    return str(res.json()["id"])


def test_patch_updates_label(client: TestClient) -> None:
    sid = _create(client)
    res = client.patch(
        f"/api/v1/sessions/{sid}",
        json={"label": "Nouveau libellé"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["label"] == "Nouveau libellé"
    # site_url préservé
    assert body["site_url"] == "https://x.fr"


def test_patch_updates_site_url(client: TestClient) -> None:
    sid = _create(client)
    res = client.patch(
        f"/api/v1/sessions/{sid}",
        json={"site_url": "https://y.fr"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["site_url"] == "https://y.fr"
    # label préservé
    assert body["label"] == "L"


def test_patch_writes_audit_entry(client: TestClient) -> None:
    sid = _create(client)
    client.patch(f"/api/v1/sessions/{sid}", json={"label": "renamed-label"})
    rows = audit.query(action="session.patch", target_id=sid)
    assert len(rows) == 1
    assert "renamed-label" in rows[0]["payload_json"]


def test_patch_empty_body_is_noop_but_returns_session(client: TestClient) -> None:
    sid = _create(client)
    res = client.patch(f"/api/v1/sessions/{sid}", json={})
    assert res.status_code == 200
    assert res.json()["label"] == "L"


def test_patch_404_on_unknown_session(client: TestClient) -> None:
    fake = "00000000-0000-0000-0000-000000000000"
    res = client.patch(f"/api/v1/sessions/{fake}", json={"label": "x"})
    assert res.status_code == 404
    assert res.json()["code"] == "session_not_found"


def test_patch_rejects_extra_field(client: TestClient) -> None:
    sid = _create(client)
    res = client.patch(
        f"/api/v1/sessions/{sid}",
        json={"label": "x", "totally_unknown": "value"},
    )
    assert res.status_code == 422
    assert res.json()["code"] == "validation_error"


def test_patch_rejects_empty_label(client: TestClient) -> None:
    sid = _create(client)
    res = client.patch(f"/api/v1/sessions/{sid}", json={"label": ""})
    assert res.status_code == 422


def test_patch_rejects_invalid_session_id(client: TestClient) -> None:
    res = client.patch("/api/v1/sessions/not-a-uuid", json={"label": "x"})
    assert res.status_code == 422

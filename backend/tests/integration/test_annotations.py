"""T-B-44 — CRUD annotations."""

from __future__ import annotations

from fastapi.testclient import TestClient


def _create_session(client: TestClient) -> str:
    res = client.post(
        "/api/v1/sessions",
        json={"label": "L", "site_url": "https://example.com"},
    )
    return res.json()["id"]


def test_create_list_annotations(client: TestClient) -> None:
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/annotations",
        json={
            "kind": "release",
            "ts": "2026-04-15T10:00:00Z",
            "label": "v2.0 deploy",
            "description": "Migration majeure",
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert body["kind"] == "release"
    assert body["session_id"] == sid

    res2 = client.get(f"/api/v1/sessions/{sid}/annotations")
    assert res2.status_code == 200
    assert len(res2.json()) == 1


def test_patch_annotation(client: TestClient) -> None:
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/annotations",
        json={"kind": "incident", "ts": "2026-04-10T08:00:00Z", "label": "5xx spike"},
    )
    aid = res.json()["id"]
    res2 = client.patch(
        f"/api/v1/sessions/{sid}/annotations/{aid}",
        json={"label": "5xx spike fixed"},
    )
    assert res2.status_code == 200
    assert res2.json()["label"] == "5xx spike fixed"


def test_delete_annotation(client: TestClient) -> None:
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/annotations",
        json={"kind": "note", "ts": "2026-04-10T08:00:00Z", "label": "todo"},
    )
    aid = res.json()["id"]
    res2 = client.delete(f"/api/v1/sessions/{sid}/annotations/{aid}")
    assert res2.status_code == 204
    res3 = client.get(f"/api/v1/sessions/{sid}/annotations")
    assert res3.json() == []


def test_create_invalid_kind_returns_422(client: TestClient) -> None:
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/annotations",
        json={"kind": "wrong", "ts": "2026-04-10T08:00:00Z", "label": "x"},
    )
    assert res.status_code == 422


def test_404_unknown_session(client: TestClient) -> None:
    res = client.post(
        "/api/v1/sessions/00000000-0000-0000-0000-000000000000/annotations",
        json={"kind": "note", "ts": "2026-04-10T08:00:00Z", "label": "x"},
    )
    assert res.status_code == 404


def test_patch_unknown_annotation_404(client: TestClient) -> None:
    sid = _create_session(client)
    res = client.patch(
        f"/api/v1/sessions/{sid}/annotations/00000000-0000-0000-0000-000000000000",
        json={"label": "x"},
    )
    assert res.status_code == 404
